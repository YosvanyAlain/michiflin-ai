"""Single authenticated miniapp group; private feedback identity is preserved."""
from __future__ import annotations
import base64
import hashlib
import io
import re
import secrets
import time
import unicodedata
from . import config, state
from .util import clean_filename

COLORS = ('teal', 'blue', 'violet', 'rose', 'amber', 'emerald', 'indigo', 'slate', 'cyan', 'sky', 'purple', 'fuchsia', 'pink', 'red', 'orange', 'lime', 'green', 'copper', 'ocean', 'plum', 'berry', 'olive', 'graphite', 'sand')
AVATAR_STYLES = ('portrait', 'orbit', 'prism')
REACTIONS = ('👍', '❤️', '😂', '🎉', '😮', '🙏')
MAX_ATTACHMENT = 256 * 1024
MEDIA_BUDGET = 8 * 1024 * 1024
MAX_PINNED = 5
MAX_MENTIONS = 10
MAX_STATUS = 60
PRESENCE_TOUCH_SECONDS = 45
TYPING_SECONDS = 7
# Ephemeral typing state (uid -> expiry). Never persisted: a restart simply
# clears every "typing…" indicator, and no state write is spent on it.
_typing: dict[str, float] = {}
CAPABILITIES = {'presence': True, 'typing': True, 'mentions': True,
                'multi_pin': True, 'status': True, 'reactors': True}


def handle(address, args, locale='es', display_name=''):
    from . import community_chat as legacy
    def fail(es, en):
        raise legacy.CommunityError(en if locale == 'en' else es)
    with legacy._lock, state.lock:
        identity = legacy._store()
        uid, key = legacy._uid_for(address, identity['salt'])
        root = state.data.setdefault('help_group', {'members': {}, 'messages': [], 'seq': 0})
        if not identity.get('help_group_migrated'):
            for field in ('rooms', 'profiles', 'reports', 'audit', 'mutes', 'shadows', 'mods'):
                identity.pop(field, None)
            identity['help_group_migrated'] = True
            state.save()
        members, messages = root['members'], root['messages']
        me = members.get(uid)
        admin_ids = {legacy._uid_for(a, identity['salt'])[0] for a in config.owner_admin_addresses()}
        admin = config.is_owner_admin(address)
        if admin:
            admin_ids.add(uid)
        mods = root.setdefault('moderators', [])
        staff = admin or uid in mods
        banned = (legacy._is_banned(uid, key, identity) or uid in root.setdefault('bans', {})) and not admin
        action, now = str(args.get('do') or 'sync'), int(time.time())
        media = root.setdefault('media', {})
        def role(who):
            return 'admin' if who in admin_ids else 'moderator' if who in mods else 'member'
        def profile(p):
            seen = int(p.get('last_seen') or 0)
            return {k: p[k] for k in ('uid', 'alias', 'color', 'avatar', 'joined_at', 'active')} | {
                'role': role(p['uid']), 'avatar_style': p.get('avatar_style', 'portrait'),
                'status': str(p.get('status') or ''),
                # Presence is bucketed to the minute: members see "online /
                # active a while ago", never an exact activity timestamp.
                'last_seen': seen - seen % 60 if seen else 0,
                'muted_until': int(p.get('muted_until', 0)) if p.get('muted_until', 0) > now else 0}
        def pinned_ids():
            ids = root.get('pinned_ids')
            if not isinstance(ids, list):
                ids = [root['pinned']] if root.get('pinned') else []
            live = {m['id'] for m in messages}
            ids = [i for i in dict.fromkeys(ids) if i in live][:MAX_PINNED]
            root['pinned_ids'] = ids
            root['pinned'] = ids[0] if ids else ''  # legacy single-pin field
            return ids
        def typing_uids():
            for who in [w for w, until in _typing.items() if until <= now]:
                _typing.pop(who, None)
            return [w for w in _typing if w != uid and w in members and members[w].get('active')]
        def clean_mentions(value):
            # Client sends uids only; the alias snapshot is taken server-side
            # so a mention can never impersonate another member's name.
            if value is None:
                return []
            if not isinstance(value, list) or len(value) > MAX_MENTIONS:
                fail('Menciones inválidas.', 'Invalid mentions.')
            out = []
            for who in value:
                if not isinstance(who, str) or who == uid or who not in members or not members[who].get('active'):
                    continue
                if who not in [m['uid'] for m in out]:
                    out.append({'uid': who, 'alias': members[who]['alias']})
            return out
        def name(value):
            text = unicodedata.normalize('NFC', str(value or '')).strip()
            text = ''.join(c for c in text if not unicodedata.category(c).startswith('C'))
            if not 1 <= len(text) <= 48 or '@' in text or '://' in text:
                fail('Usa un nombre de 1 a 48 caracteres, sin direcciones.', 'Use a name of 1 to 48 characters, without addresses.')
            return text
        def delta_name():
            # The member's own Delta Chat display name, exposed only to
            # themselves (default_name) and used as their first alias.
            # An address-like or overlong name never leaks or blocks entry:
            # it is dropped/truncated and a neutral alias takes its place.
            text = unicodedata.normalize('NFC', str(display_name or '')).strip()
            text = ' '.join(''.join(c for c in text
                                    if not unicodedata.category(c).startswith('C')).split())
            if not text or '@' in text or '://' in text:
                return ''
            return text[:48].strip()
        def joined():
            if not me or not me['active']:
                fail('Únete primero al grupo.', 'Join the group first.')
        def can_write():
            joined()
            if me.get('muted_until', 0) > now and not staff:
                fail('Estás silenciado temporalmente.', 'You are temporarily muted.')
        def find_message():
            joined()
            msg = next((m for m in messages if m['id'] == args.get('id')), None)
            if not msg:
                fail('Mensaje no disponible.', 'Message unavailable.')
            return msg
        def attachment(value):
            if not isinstance(value, dict):
                fail('Adjunto inválido.', 'Invalid attachment.')
            try:
                encoded = value.get('data', '')
                if not isinstance(encoded, str) or len(encoded) > MAX_ATTACHMENT * 4 // 3 + 8:
                    raise ValueError()
                data = base64.b64decode(encoded, validate=True)
                if not 0 < len(data) <= MAX_ATTACHMENT:
                    raise ValueError()
                filename = clean_filename(str(value.get('name') or 'archivo'))
                kind, mime = 'file', 'application/octet-stream'
                if str(value.get('mime', '')).startswith('image/'):
                    from PIL import Image, ImageOps
                    with Image.open(io.BytesIO(data)) as image:
                        if image.width * image.height > 16_000_000:
                            raise ValueError()
                        image = ImageOps.exif_transpose(image).convert('RGB')
                        image.thumbnail((1280, 1280))
                        output = io.BytesIO()
                        image.save(output, format='JPEG', quality=78, optimize=True)
                        data = output.getvalue()
                    if len(data) > MAX_ATTACHMENT:
                        raise ValueError()
                    filename = clean_filename(filename.rsplit('.', 1)[0] + '.jpg')
                    kind, mime = 'image', 'image/jpeg'
                elif str(value.get('mime', '')).startswith('audio/'):
                    if data.startswith(b'OggS'): mime = 'audio/ogg'
                    elif data.startswith(b'RIFF') and data[8:12] == b'WAVE': mime = 'audio/wav'
                    elif data.startswith(b'\x1aE\xdf\xa3'): mime = 'audio/webm'
                    elif data.startswith(b'ID3') or (len(data) > 1 and data[0] == 255 and data[1] & 224 == 224): mime = 'audio/mpeg'
                    elif len(data) > 12 and data[4:8] == b'ftyp': mime = 'audio/mp4'
                    else: raise ValueError()
                    kind = 'audio'
                ident = secrets.token_hex(12)
                meta = {'id': ident, 'name': filename, 'mime': mime, 'kind': kind, 'size': len(data), 'sha256': hashlib.sha256(data).hexdigest()}
                return meta, dict(meta, data=base64.b64encode(data).decode(), at=now)
            except Exception:
                fail('Adjunto no válido o mayor de 256 KB.', 'Invalid attachment or larger than 256 KB.')
        def public_message(m):
            result = {k: v for k, v in m.items() if k not in ('nonce', 'reactions', 'poll')}
            result['author'] = profile(members[m['uid']])
            result['mentions'] = [dict(x) for x in m.get('mentions') or []]
            result['reactions'] = [{'emoji': emoji, 'count': sum(v == emoji for v in m.get('reactions', {}).values()),
                                    'mine': m.get('reactions', {}).get(uid) == emoji,
                                    'by': [members[w]['alias'] for w, v in m.get('reactions', {}).items()
                                           if v == emoji and w in members]}
                                   for emoji in REACTIONS if emoji in m.get('reactions', {}).values()]
            if m.get('poll'):
                poll = m['poll']; votes = poll.get('votes', {})
                result['poll'] = {'question': poll['question'], 'options': [{'text': text, 'count': sum(v == i for v in votes.values())} for i, text in enumerate(poll['options'])],
                                  'mine': votes.get(uid), 'total': len(votes), 'closed': bool(poll.get('closed'))}
            readers = [p for p in members.values() if p['uid'] != m['uid'] and p.get('read_seq', 0) >= m['seq']]
            result['read_count'] = len(readers)
            if m['uid'] == uid:  # who read it is only shown to its author
                result['read_by'] = [p['alias'] for p in readers]
            if m.get('attachment'):
                result['attachment'] = dict(m['attachment'], available=m['attachment']['id'] in media)
            return result
        if action == 'summary':
            return {'subscribed': bool(me and me['active'] and not banned), 'seq': max((m['seq'] for m in messages if m['uid'] != uid), default=0)}
        if banned:
            fail('Tu acceso al grupo está suspendido.', 'Your group access is suspended.')
        if me and me.get('active') and action not in ('leave', 'summary'):
            # Presence heartbeat without a seq bump: other clients learn it
            # from the lightweight unchanged-sync payload, so polling stays
            # cheap and message nodes are never repainted for presence.
            if now - int(me.get('last_seen') or 0) >= PRESENCE_TOUCH_SECONDS:
                me['last_seen'] = now; state.save()
        if action == 'typing':
            can_write()
            if args.get('stop'):
                _typing.pop(uid, None)
            else:
                _typing[uid] = now + TYPING_SECONDS
            return {'ok': True, 'typing': typing_uids(), 'server_time': now}
        if action in ('join', 'set_profile'):
            alias = name(args.get('alias') or (me or {}).get('alias') or delta_name() or ('Miembro' if locale != 'en' else 'Member'))
            color = args.get('color', (me or {}).get('color', 'teal'))
            style = args.get('avatar_style', (me or {}).get('avatar_style', 'portrait'))
            if isinstance(color, str) and re.fullmatch(r'#[0-9a-fA-F]{6}', color):
                color = color.lower()
            if (not isinstance(color, str) or (color not in COLORS and not re.fullmatch(r'#[0-9a-f]{6}', color))) or style not in AVATAR_STYLES:
                fail('Estilo de perfil inválido.', 'Invalid profile style.')
            status = (me or {}).get('status', '')
            if 'status' in args:
                raw = args.get('status')
                if not isinstance(raw, str):
                    fail('Estado inválido.', 'Invalid status.')
                status = ' '.join(''.join(c for c in unicodedata.normalize('NFC', raw)
                                           if not unicodedata.category(c).startswith('C')).split())
                if len(status) > MAX_STATUS or '://' in status:
                    fail('Usa un estado de hasta 60 caracteres, sin enlaces.',
                         'Use a status of up to 60 characters, without links.')
            seed = args.get('avatar_seed', '')
            if seed and (not isinstance(seed, str) or not re.fullmatch('[0-9a-f]{24}', seed) or any(p['avatar'] == seed and p['uid'] != uid for p in members.values())):
                fail('Ese avatar no está disponible.', 'That avatar is unavailable.')
            if not me:
                me = {'uid': uid, 'alias': alias, 'color': color, 'avatar': '', 'joined_at': now, 'active': True}
                members[uid] = me
            me.update(alias=alias, color=color, avatar_style=style, active=True,
                      status=status, last_seen=now)
            if seed:
                me['avatar'] = seed
            elif not me['avatar'] or args.get('new_avatar'):
                used = {p['avatar'] for p in members.values()}
                avatar = secrets.token_hex(12)
                while avatar in used: avatar = secrets.token_hex(12)
                me['avatar'] = avatar
            root['seq'] += 1; state.save()
        elif action == 'leave':
            _typing.pop(uid, None)
            if me:
                me['active'] = False; root['seq'] += 1; state.save()
        elif action == 'read':
            joined()
            revision = args.get('seq')
            if type(revision) is not int or revision < 0 or revision > max((m['seq'] for m in messages), default=0):
                fail('Lectura inválida.', 'Invalid read cursor.')
            if revision > me.get('read_seq', 0):
                me['read_seq'] = revision; root['seq'] += 1; state.save()
            return {'ok': True}
        elif action == 'get_media':
            joined()
            item = media.get(str(args.get('id') or ''))
            if not item or not any(m.get('attachment', {}).get('id') == item['id'] for m in messages):
                fail('El adjunto ya no está disponible.', 'Attachment is no longer available.')
            return {k: v for k, v in item.items() if k != 'at'}
        elif action == 'send':
            can_write()
            text = str(args.get('text') or '').replace('\r\n', '\n').strip()
            poll = None
            if args.get('poll'):
                value = args['poll']
                if not isinstance(value, dict): fail('Encuesta inválida.', 'Invalid poll.')
                question = str(value.get('question') or '').strip()
                options = value.get('options')
                if not question or len(question) > 180 or not isinstance(options, list) or not 2 <= len(options) <= 6 or any(not isinstance(o, str) or not o.strip() or len(o) > 100 for o in options) or len({o.strip().casefold() for o in options}) != len(options):
                    fail('Escribe una pregunta y de 2 a 6 opciones diferentes.', 'Enter a question and 2 to 6 different options.')
                poll = {'question': question, 'options': [o.strip() for o in options], 'votes': {}}
            if len(text) > 2000 or (not text and not args.get('attachment') and not poll) or (poll and args.get('attachment')):
                fail('Mensaje inválido o mayor de 2000 caracteres.', 'Invalid message or longer than 2000 characters.')
            nonce = str(args.get('nonce') or '')[:80]
            old = next((m for m in messages if nonce and m.get('nonce') == nonce and m['uid'] == uid), None)
            if not old:
                if now - me.get('last_sent', 0) < 2:
                    fail('Espera un momento antes de enviar.', 'Wait a moment before sending.')
                reply_to = str(args.get('reply_to') or '')[:40]
                if reply_to and not any(m['id'] == reply_to for m in messages):
                    fail('El mensaje al que respondes ya no está disponible.', 'The message you are replying to is no longer available.')
                meta, stored = attachment(args['attachment']) if args.get('attachment') else (None, None)
                root['seq'] += 1
                message = {'id': secrets.token_hex(10), 'seq': root['seq'], 'uid': uid, 'text': text, 'at': now, 'nonce': nonce, 'reply_to': reply_to,
                           'mentions': clean_mentions(args.get('mentions'))}
                _typing.pop(uid, None)
                if poll: message['poll'] = poll
                if meta: message['attachment'] = meta; media[meta['id']] = stored
                messages.append(message); del messages[:-500]
                referenced = {m['attachment']['id'] for m in messages if m.get('attachment')}
                for ident in list(media):
                    if ident not in referenced: media.pop(ident)
                while sum(item['size'] for item in media.values()) > MEDIA_BUDGET or len(media) > 80:
                    media.pop(next(iter(media)))
                me['last_sent'] = now; state.save()
        elif action in ('react', 'vote', 'close_poll', 'report'):
            can_write(); msg = find_message()
            if now - me.get('interaction_window', 0) >= 60:
                me.update(interaction_window=now, interaction_count=0)
            if me.get('interaction_count', 0) >= 60:
                fail('Demasiadas acciones. Espera un momento.', 'Too many actions. Wait a moment.')
            me['interaction_count'] = me.get('interaction_count', 0) + 1
            if action == 'react':
                emoji = args.get('emoji')
                if emoji not in REACTIONS: fail('Reacción inválida.', 'Invalid reaction.')
                reactions = msg.setdefault('reactions', {})
                if reactions.get(uid) == emoji: reactions.pop(uid)
                else: reactions[uid] = emoji
            elif action == 'vote':
                poll, option = msg.get('poll'), args.get('option')
                if not poll or poll.get('closed') or type(option) is not int or not 0 <= option < len(poll['options']):
                    fail('Voto no disponible.', 'Vote unavailable.')
                poll['votes'][uid] = option
            elif action == 'close_poll':
                if not msg.get('poll') or not (staff or msg['uid'] == uid): fail('No permitido.', 'Not allowed.')
                msg['poll']['closed'] = True
            else:
                reports = root.setdefault('reports', [])
                if not any(r['id'] == msg['id'] and r['by'] == uid for r in reports):
                    reports.append({'id': msg['id'], 'by': uid, 'reason': str(args.get('reason') or '')[:240], 'at': now})
                    del reports[:-100]
            root['seq'] += 1; state.save()
        elif action == 'moderate':
            joined()
            target, operation = str(args.get('uid') or ''), args.get('action')
            if not staff or target not in members or target == uid or role(target) == 'admin' or (role(target) == 'moderator' and not admin):
                fail('Moderación no permitida.', 'Moderation not allowed.')
            if operation in ('promote', 'demote') and not admin: fail('Solo el administrador puede cambiar roles.', 'Only the administrator can change roles.')
            if operation == 'mute': members[target]['muted_until'] = now + 3600
            elif operation == 'unmute': members[target]['muted_until'] = 0
            elif operation == 'ban': root['bans'][target] = {'at': now}; members[target]['active'] = False
            elif operation == 'unban': root['bans'].pop(target, None)
            elif operation == 'promote':
                if target not in mods: mods.append(target)
            elif operation == 'demote':
                if target in mods: mods.remove(target)
            else: fail('Acción inválida.', 'Invalid action.')
            root['seq'] += 1; state.save()
        elif action == 'dismiss_report':
            joined()
            if not staff: fail('No permitido.', 'Not allowed.')
            root['reports'] = [r for r in root.get('reports', []) if r['id'] != args.get('id')]
            root['seq'] += 1; state.save()
        elif action in ('edit', 'pin', 'delete'):
            can_write(); msg = find_message()
            if action == 'edit':
                if msg['uid'] != uid or now - msg['at'] > 900 or msg.get('poll'):
                    fail('Solo puedes editar tus mensajes de texto durante 15 minutos.', 'You can only edit your text messages within 15 minutes.')
                text = str(args.get('text') or '').replace('\r\n', '\n').strip()
                if len(text) > 2000 or (not text and not msg.get('attachment')): fail('Texto inválido.', 'Invalid text.')
                msg.update(text=text, edited_at=now)
                if 'mentions' in args:
                    msg['mentions'] = clean_mentions(args.get('mentions'))
            elif action == 'pin':
                if not staff: fail('Solo el equipo puede fijar mensajes.', 'Only staff can pin messages.')
                ids = pinned_ids()
                if msg['id'] in ids:
                    ids.remove(msg['id'])
                elif len(ids) >= MAX_PINNED:
                    fail(f'Ya hay {MAX_PINNED} mensajes fijados. Desfija uno primero.',
                         f'There are already {MAX_PINNED} pinned messages. Unpin one first.')
                else:
                    ids.append(msg['id'])
                root['pinned_ids'] = ids; root['pinned'] = ids[0] if ids else ''
            else:
                if not (staff or msg['uid'] == uid): fail('No puedes borrar ese mensaje.', 'You cannot delete that message.')
                messages.remove(msg)
                if msg.get('attachment'): media.pop(msg['attachment']['id'], None)
                ids = [i for i in pinned_ids() if i != msg['id']]
                root['pinned_ids'] = ids; root['pinned'] = ids[0] if ids else ''
            root['seq'] += 1; state.save()
        elif action not in ('sync', 'status', 'members'):
            fail('Acción no disponible.', 'Action unavailable.')
        subscribed = bool(me and me['active'])
        if action == 'sync' and subscribed and type(args.get('since_seq')) is int and args['since_seq'] == root['seq']:
            return {'unchanged': True, 'seq': root['seq'], 'server_time': now,
                    'typing': typing_uids(),
                    'presence': [{'uid': p['uid'], 'last_seen': profile(p)['last_seen']}
                                 for p in members.values() if p['active']]}
        result = {'joined': subscribed, 'me': profile(me) if me else None, 'default_name': delta_name(), 'admin': admin, 'staff': staff,
                  'seq': root['seq'], 'colors': list(COLORS), 'avatar_styles': list(AVATAR_STYLES), 'reaction_options': list(REACTIONS),
                  'pinned': (pinned_ids()[0] if pinned_ids() else '') if subscribed else '',
                  'pinned_ids': pinned_ids() if subscribed else [],
                  'typing': typing_uids() if subscribed else [],
                  'capabilities': dict(CAPABILITIES),
                  'server_time': now, 'attachment_limit': MAX_ATTACHMENT,
                  'members': [profile(p) for p in members.values() if p['active']] if subscribed else [],
                  'messages': [public_message(m) for m in messages] if subscribed else []}
        if subscribed and staff:
            result['moderation'] = {'restricted': [profile(p) | {'banned': p['uid'] in root['bans']} for p in members.values() if p['uid'] in root['bans'] or p.get('muted_until', 0) > now],
                                    'reports': [{'id': r['id'], 'reason': r['reason'], 'at': r['at']} for r in root.get('reports', [])]}
        return result
