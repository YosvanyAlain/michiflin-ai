"""Single opt-in help group. Legacy ticket identity stays in community_chat."""
from __future__ import annotations
import re
import secrets
import time
import unicodedata
from . import config, state

COLORS = ('teal', 'blue', 'violet', 'rose', 'amber', 'emerald', 'indigo', 'slate')


def handle(address, args, locale='es', display_name=''):
    from . import community_chat as legacy
    def fail(es, en):
        raise legacy.CommunityError(en if locale == 'en' else es)
    with legacy._lock, state.lock:
        identity = legacy._store()
        uid, key = legacy._uid_for(address, identity['salt'])
        root = state.data.setdefault('help_group', {'members': {}, 'messages': [], 'seq': 0})
        # Chat history/profiles are intentionally not imported. Keep salt for tickets.
        if not identity.get('help_group_migrated'):
            for field in ('rooms', 'profiles', 'reports', 'audit', 'mutes', 'shadows', 'mods'):
                identity.pop(field, None)
            identity['help_group_migrated'] = True
            state.save()
        members = root['members']
        me = members.get(uid)
        admin = config.is_owner_admin(address)
        banned = legacy._is_banned(uid, key, identity) and not admin
        action = str(args.get('do') or 'sync')
        now = int(time.time())
        def profile(p):
            return {k: p[k] for k in ('uid', 'alias', 'color', 'avatar', 'joined_at', 'active')}
        def name(value):
            text = unicodedata.normalize('NFC', str(value or '')).strip()
            text = ''.join(c for c in text if not unicodedata.category(c).startswith('C'))
            if not 1 <= len(text) <= 48 or '@' in text or '://' in text:
                fail('Usa un nombre de 1 a 48 caracteres, sin direcciones.', 'Use a name of 1 to 48 characters, without addresses.')
            return text
        if action == 'summary':
            return {'subscribed': bool(me and me['active'] and not banned), 'seq': max((m['seq'] for m in root['messages'] if m['uid'] != uid), default=0)}
        if banned:
            fail('Tu acceso al grupo está suspendido.', 'Your group access is suspended.')
        if action in ('join', 'set_profile'):
            alias = name(args.get('alias') or (me or {}).get('alias') or display_name or ('Miembro' if locale != 'en' else 'Member'))
            color = args.get('color', (me or {}).get('color', 'teal'))
            if color not in COLORS:
                fail('Color inválido.', 'Invalid color.')
            if not me:
                me = {'uid': uid, 'alias': alias, 'color': color, 'avatar': '', 'joined_at': now, 'active': True}
                members[uid] = me
            me.update(alias=alias, color=color, active=True)
            if not me['avatar'] or args.get('new_avatar'):
                used = {p['avatar'] for p in members.values()}
                avatar = secrets.token_hex(12)
                while avatar in used:
                    avatar = secrets.token_hex(12)
                me['avatar'] = avatar
            root['seq'] += 1
            state.save()
        elif action == 'leave':
            if me:
                me['active'] = False
                root['seq'] += 1
                state.save()
        elif action == 'send':
            if not me or not me['active']:
                fail('Únete primero al grupo.', 'Join the group first.')
            text = str(args.get('text') or '').replace('\r\n', '\n').strip()
            if not text or len(text) > 2000:
                fail('Escribe entre 1 y 2000 caracteres.', 'Write between 1 and 2000 characters.')
            nonce = str(args.get('nonce') or '')[:80]
            old = next((m for m in root['messages'] if nonce and m.get('nonce') == nonce and m['uid'] == uid), None)
            if not old:
                if now - me.get('last_sent', 0) < 2:
                    fail('Espera un momento antes de enviar.', 'Wait a moment before sending.')
                reply_to = str(args.get('reply_to') or '')[:40]
                if reply_to and not any(m['id'] == reply_to for m in root['messages']):
                    fail('El mensaje al que respondes ya no está disponible.', 'The message you are replying to is no longer available.')
                root['seq'] += 1
                root['messages'].append({'id': secrets.token_hex(10), 'seq': root['seq'], 'uid': uid, 'text': text, 'at': now, 'nonce': nonce, 'reply_to': reply_to})
                root['messages'] = root['messages'][-500:]
                me['last_sent'] = now
                state.save()
        elif action in ('edit', 'pin'):
            msg = next((m for m in root['messages'] if m['id'] == args.get('id')), None)
            if not me or not me['active'] or not msg:
                fail('Mensaje no disponible.', 'Message unavailable.')
            if action == 'edit':
                if msg['uid'] != uid or now - msg['at'] > 900:
                    fail('Solo puedes editar tus mensajes durante 15 minutos.', 'You can only edit your messages within 15 minutes.')
                text = str(args.get('text') or '').replace('\r\n', '\n').strip()
                if not text or len(text) > 2000:
                    fail('Escribe entre 1 y 2000 caracteres.', 'Write between 1 and 2000 characters.')
                msg.update(text=text, edited_at=now)
            else:
                if not admin:
                    fail('Solo el administrador puede fijar mensajes.', 'Only the administrator can pin messages.')
                root['pinned'] = '' if root.get('pinned') == msg['id'] else msg['id']
            root['seq'] += 1
            state.save()
        elif action == 'delete':
            msg = next((m for m in root['messages'] if m['id'] == args.get('id')), None)
            if not me or not me['active'] or not msg or not (admin or msg['uid'] == uid):
                fail('No puedes borrar ese mensaje.', 'You cannot delete that message.')
            root['messages'].remove(msg)
            if root.get('pinned') == msg['id']:
                root['pinned'] = ''
            root['seq'] += 1
            state.save()
        elif action not in ('sync', 'status', 'members'):
            fail('Acción no disponible.', 'Action unavailable.')
        joined = bool(me and me['active'])
        if action == 'sync' and joined and type(args.get('since_seq')) is int and args['since_seq'] == root['seq']:
            return {'unchanged': True, 'seq': root['seq'], 'server_time': now}
        return {'joined': joined, 'me': profile(me) if me else None, 'default_name': display_name if '@' not in display_name else '', 'admin': admin,
                'seq': root['seq'], 'colors': list(COLORS), 'pinned': root.get('pinned', '') if joined else '', 'server_time': now,
                'members': [profile(p) for p in members.values() if p['active']] if joined else [],
                'messages': [{k: v for k, v in m.items() if k != 'nonce'} | {'author': profile(members[m['uid']])} for m in root['messages']] if joined else []}
