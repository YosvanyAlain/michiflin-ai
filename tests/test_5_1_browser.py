"""Mobile and bilingual WebXDC integration against a synthetic Delta bridge."""
from __future__ import annotations


import pytest
from unittest import mock

from michiflin import chat, local_ai, miniapp, state

from tests.test_webxdc_browser import browser_fixture, screenshot_if_requested


@pytest.mark.parametrize("language,width", [("es", 320), ("en", 375)])
def test_mobile_agent_layout_settings_and_maintenance_are_explicit(language, width):
    with browser_fixture(language, {"width": width, "height": 720}) as (page, errors):
        page.locator('.tab[data-tab="ai"]:visible').click()
        page.get_by_text("Agente" if language == "es" else "Agent", exact=True).first.click()
        page.get_by_role("radio", name="Con IA / API" if language == "es" else "With AI / API").click()
        page.locator(".agent-picker").wait_for(state="visible")
        assert page.evaluate("document.querySelector('#view').scrollWidth <= document.querySelector('#view').clientWidth")
        # Neither the two mode buttons nor their text overlap on small screens.
        boxes = page.locator('.agent-mode [role="radio"]').evaluate_all("nodes => nodes.map(n => {let r=n.getBoundingClientRect(); return {left:r.left,right:r.right,top:r.top,bottom:r.bottom}})")
        assert boxes[0]["right"] <= boxes[1]["left"] + 1
        mode = page.locator(".agent-mode").bounding_box()
        meta = page.locator(".chat-meta").bounding_box()
        assert mode["y"] + mode["height"] <= meta["y"] + 1
        view = page.locator("#view").bounding_box()
        assert mode["y"] >= view["y"] - 2 and mode["y"] + mode["height"] <= view["y"] + view["height"] + 2
        page.locator("#view").evaluate("e => {e.scrollTop=e.scrollHeight}")
        sticky = page.locator(".agent-mode").bounding_box()
        assert sticky["y"] >= view["y"] - 2 and sticky["y"] + sticky["height"] <= view["y"] + view["height"]
        screenshot_if_requested(page, f"{language}-320-agent-5-1")
        assert page.locator(".composer button[aria-label]").count() >= 2  # attachment and send

        page.locator("#gear").click()
        page.locator('[data-setting-section="privacy"]').click()
        assert page.locator(".mode-killswitch").count() == 0
        assert page.evaluate("window.__sentUpdates.filter(x => ['kill_switch','nauta_strict'].includes(x.payload?.op)).length") == 0
        # Administration now lives in the dedicated support category, not on
        # the settings landing page. Exercise the real categorized navigation.
        page.locator("#gear").click()
        page.locator('[data-setting-section="support"]').click()
        page.get_by_text("Administración" if language == "es" else "Administration", exact=True).first.click()
        holder = page.locator(".maintenance-settings")
        holder.wait_for(state="visible")
        assert not holder.locator('input[type="checkbox"]').is_checked()
        assert page.evaluate("window.__sentUpdates.filter(x => x.payload?.op === 'maintenance_notice').length") == 0
        holder.locator('input[type="checkbox"]').check()
        holder.get_by_label("Duración en minutos" if language == "es" else "Duration in minutes").fill("300")
        assert page.evaluate("window.__sentUpdates.filter(x => x.payload?.op === 'maintenance_notice').length") == 0
        holder.get_by_role("button", name="Guardar aviso" if language == "es" else "Save notice").click()
        page.wait_for_function("window.__sentUpdates.some(x => x.payload?.op === 'maintenance_notice' && x.payload.args.minutes === 300 && x.payload.args.active === true)")
        screenshot_if_requested(page, f"{language}-maintenance-5-1")
        assert errors == []


@pytest.mark.parametrize("language", ["es", "en"])
def test_weather_is_data_driven_and_restored_rates_are_available(language):
    with browser_fixture(language, {"width": 375, "height": 844}) as (page, errors):
        page.evaluate("go('weather')")
        page.locator("#view input").fill("Havana")
        page.locator("#view .search-field button").click()
        page.locator(".weather-hero").wait_for(state="visible")
        assert "28" in page.locator(".weather-temp").inner_text()
        assert page.locator(".weather-day").count() == 2
        assert page.locator(".weather-hero svg").count() >= 4
        assert page.locator(".weather-result select").count() == 1
        page.locator(".weather-result select").select_option("2")
        page.wait_for_function("window.__sentUpdates.some(x => x.payload?.op === 'weather' && x.payload.args.place_id === 2)")
        screenshot_if_requested(page, f"{language}-weather-5-1")
        page.evaluate("go('rates')")
        assert page.locator(".rate-chart, .rate-history-table").count() == 0
        page.locator(".rate-grid .rate").first.wait_for()
        page.wait_for_function("window.__sentUpdates.some(x => x.payload?.op === 'rates')")
        assert errors == []


@pytest.mark.parametrize("language", ["es", "en"])
def test_nested_model_and_image_selection_with_legacy_history_preserved(language):
    with browser_fixture(language, {"width": 390, "height": 844}) as (page, errors):
        page.evaluate("""() => {
          cache.models = {reset: Date.now()/1000+86400, pin:'', providers:[{key:'test', name:'Test Provider', daily:100, used:2, cooldown:0, personal:false,
            models:[{key:'test:alpha',title:'Alpha',id:'alpha',roles:['chat','reason'],daily:10,used:1,cooldown:0,accepts:['document','image']},
              {key:'test:beta',title:'Beta',id:'beta',roles:['chat','code'],daily:10,used:1,cooldown:0,accepts:['document']}] }],
            images:[{key:'demo:flux',label:'FLUX Paint',daily:10,used:1,cooldown:0,personal:false},{key:'demo:sdxl',label:'SDXL Paint',daily:10,used:0,cooldown:0,personal:false}] };
          store.set('chat.auto',[{role:'user',text:'legacy preserved',ts:1}]); saveCache(); goTab('ai');
        }""")
        assert page.get_by_text("Conversación automática anterior" if language == "es" else "Previous automatic conversation").count() == 1
        assert page.locator(".provider-card:not([open])").count() == 1
        page.locator(".provider-card > summary").click()
        assert page.locator(".provider-card .model-category").count() == 2
        assert page.get_by_text("1 modelo" if language == "es" else "1 model", exact=True).count() == 2
        page.locator(".provider-card .model-category").first.locator("summary").click()
        assert page.locator(".provider-card .model-choice:visible").count() >= 1
        page.get_by_text("Agente" if language == "es" else "Agent", exact=True).first.click()
        page.get_by_role("radio", name="Con IA / API" if language == "es" else "With AI / API").click()
        page.locator(".agent-picker > summary").click()
        page.locator(".agent-provider > summary").click()
        page.locator(".agent-provider .model-category").first.locator("summary").click()
        page.get_by_role("button", name="Alpha", exact=False).first.click()
        assert page.evaluate("prefs.agentModel") == "test:alpha"
        assert page.evaluate("store.get('chat.auto')[0].text") == "legacy preserved"
        page.evaluate("go('images')")
        assert not page.locator(".image-model-picker").evaluate("node=>node.open")
        page.locator(".image-model-picker > summary").click()
        page.locator(".image-provider > summary").click()
        assert page.locator(".image-provider .image-family").count() == 2
        assert page.get_by_text("1 modelo" if language == "es" else "1 model", exact=True).count() == 2
        page.locator(".image-family").filter(has_text="Stable Diffusion").locator("summary").click()
        page.get_by_role("button", name="SDXL Paint", exact=False).click()
        assert page.evaluate("prefs.imageModel") == "demo:sdxl"
        assert page.evaluate("store.get('chat.auto')[0].text") == "legacy preserved"
        screenshot_if_requested(page, f"{language}-models-5-1")
        assert errors == []


@pytest.mark.parametrize("language", ["es", "en"])
def test_failed_model_fallback_uses_unified_agent_without_resetting_selection(language):
    with browser_fixture(language, {"width": 320, "height": 720}) as (page, errors):
        page.evaluate("""() => {
          prefs.agentModel = 'test:chosen';
          saveMessages('smart_agent', [
            {role:'user',text:'Retry this task',ts:101},
            {role:'assistant',text:'',error:'SIMULATED failure',ts:102}
          ]);
          go('chat', {space:'smart_agent'});
        }""")
        page.get_by_role("button", name="Usar Agente con IA (automático)" if language == "es" else "Use AI Agent (automatic)").click()
        request = page.evaluate("window.__sentUpdates.map(x => x.payload).filter(x => x && x.op === 'ask').at(-1).args")
        assert request["space"] == "smart_agent"
        assert "agent_model" not in request
        assert page.evaluate("prefs.agentModel") == "test:chosen"
        assert page.evaluate("(store.get('chat.auto', []) || []).length") == 0
        assert errors == []


@pytest.mark.parametrize("language", ["es", "en"])
def test_retry_never_silently_drops_lost_attachment(language):
    with browser_fixture(language, {"width": 320, "height": 720}) as (page, errors):
        page.evaluate("""() => {
          saveMessages('smart_agent', [
            {role:'user',text:'Please read',ts:201,file:{name:'example.txt',size:10,kind:'document'}},
            {role:'assistant',text:'',error:'SIMULATED failure',ts:202}
          ]);
          go('chat', {space:'smart_agent'});
        }""")
        page.get_by_role("button", name="Usar Agente con IA (automático)" if language == "es" else "Use AI Agent (automatic)").click()
        page.get_by_text("El adjunto ya no está en memoria. Vuelve a adjuntarlo para reintentar." if language == "es" else
                         "The attachment is no longer in memory. Attach it again to retry.").wait_for()
        assert page.evaluate("window.__sentUpdates.filter(x => x.payload && x.payload.op === 'ask').length") == 0
        assert errors == []


@pytest.mark.parametrize("language", ["es", "en"])
def test_restored_rates_open_and_replace_cached_values(language):
    with browser_fixture(language, {"width": 320, "height": 800}) as (page, errors):
        page.evaluate("""() => {
          store.set('rates', {rates:{USD:855}, derived_allowed:true});
          go('rates');
        }""")
        page.locator('.rate-grid .rate').first.wait_for()
        assert page.locator('.convert-row').count() == 1
        page.wait_for_function("window.__sentUpdates.some(x => x.payload?.op === 'rates')")
        page.wait_for_function("store.get('rates').rates.USD === 390")
        assert errors == []


@pytest.mark.parametrize("language,width", [("es", 320), ("en", 375)])
def test_home_restored_rates_banner_with_cached_values(language, width):
    with browser_fixture(language, {"width": width, "height": 800}) as (page, errors):
        page.evaluate("""() => {
          store.set('rates', {rates:{USD:855}, derived_allowed:true});
          go('home');
        }""")
        page.locator('.home-banner-dot').nth(1).click()
        assert page.locator('.rate-banner').count() == 1
        assert '855' in page.locator('.rate-banner').inner_text()
        assert page.evaluate("document.querySelector('#view').scrollWidth <= document.querySelector('#view').clientWidth")
        assert errors == []


@pytest.mark.parametrize("language", ["es", "en"])
def test_single_guest_mobile_uses_real_access_handlers(language, monkeypatch):
    from michiflin import access, admin, config, miniapp, state
    access.reset()
    monkeypatch.setattr(config, "OWNER_ADDRESS", "owner@example.org")
    monkeypatch.setattr(config, "OWNER_ONLY", True)
    monkeypatch.setattr(config, "MAINTENANCE_MODE", False)
    monkeypatch.setattr(state, "save", lambda: None)
    monkeypatch.setattr(state, "maintenance_active", lambda: False)
    monkeypatch.setattr(admin, "_set_blocked_contact", lambda *_: True)
    monkeypatch.setattr(miniapp.perf, "snapshot", lambda *_a, **_kw: None)
    monkeypatch.setattr(miniapp.usage, "report", lambda *_a, **_kw: None)
    monkeypatch.setitem(state.data, "access", {"allowed": ["historical@example.org"], "blocked": [], "attempts": {}, "alerts": True})
    try:
        with browser_fixture(language, {"width": 320, "height": 800}, real_access=True) as (page, errors):
            page.evaluate("go('admin')")
            card = page.locator(".single-guest")
            card.wait_for(state="visible")
            card.locator("input").fill("guest@example.org")
            card.locator("select").select_option("60")
            assert not admin.is_allowed("guest@example.org")
            card.locator("button").click()
            assert not admin.is_allowed("guest@example.org")  # confirmation is deliberate
            page.locator("#sheet .btn.danger").click()
            page.get_by_text("guest@example.org", exact=True).wait_for(state="visible")
            assert admin.is_allowed("guest@example.org") and not admin.is_allowed("historical@example.org")
            assert access.snapshot()["guests"] == ["guest@example.org"]
            assert page.evaluate("document.querySelector('#view').scrollWidth <= document.querySelector('#view').clientWidth")
            screenshot_if_requested(page, f"{language}-single-guest")
            assert errors == []
    finally:
        access.reset()


@pytest.mark.parametrize('language,width', [('es', 320), ('en', 375)])
def test_bilingual_help_includes_restored_rates_and_explains_receipts(language, width):
    with browser_fixture(language, {'width': width, 'height': 800}) as (page, errors):
        page.evaluate("go('help')")
        assert 'elTOQUE' in page.locator('#view').inner_text()
        assert '#Guías' not in page.locator('#view').inner_text()
        assert '#Guides' not in page.locator('#view').inner_text()
        assert ('recibos de lectura' if language == 'es' else 'read receipts') in page.locator('details.help').first.inner_text()
        assert page.evaluate("document.querySelector('#view').scrollWidth <= document.querySelector('#view').clientWidth")
        assert errors == []


@pytest.mark.parametrize("engine", ["chromium", "webkit"])
@pytest.mark.parametrize("language,question,answer,signature", [
    ("es", "¿Cómo te llamas?", "Me llamo Michiflin.", "IA local"),
    ("en", "What is your name?", "My name is Michiflin.", "Local AI"),
])
def test_existing_app_displays_local_answer_in_original_bubble_footer(monkeypatch, language, question, answer, signature, engine):
    # The Python handler is real but the local model is a synthetic result; the
    # app files and Delta bridge are the exact existing ones, with no live bot.
    monkeypatch.setenv("LOCAL_GGUF_ENABLED", "1")
    monkeypatch.setenv("LOCAL_GGUF_ACTIONS_TEST", "1")
    sender = "browser-fixture@example.test"
    local_ai.forget(791, sender)
    try:
        with mock.patch.object(chat, "sender", return_value=sender), \
             mock.patch.object(local_ai, "complete", return_value=local_ai.Result("ok", answer)):
            result = miniapp.op_ask(791, {"space": "agent", "text": question}, language)
        assert result["text"] == answer and result["sig"] == signature
        with browser_fixture(language, {"width": 375, "height": 812}, engine=engine) as (page, errors):
            page.evaluate("""value => {
              window.__fixtureAskResult = value;
              store.set('chat.agent', [{role:'user', text:'HISTORIAL SIMULADO', ts:1},
                {role:'assistant', text:'Conservado', ts:1}]);
              Object.defineProperty(navigator, 'clipboard', {configurable:true,
                value:{writeText:async text => {window.__copied = text}}});
            }""", result)
            page.locator('.tab[data-tab="ai"]:visible').click()
            page.get_by_text("Agente" if language == "es" else "Agent", exact=True).first.click()
            page.locator("#view textarea").fill(question)
            page.locator("#view .composer button.primary").click()
            bubble = page.locator(".bubble.bot").last
            bubble.locator(".rich").get_by_text(answer, exact=True).wait_for(state="visible")
            # WebKit may include the paragraph's presentation newline.
            assert bubble.locator(".rich").inner_text().strip() == answer
            assert bubble.locator(".bubble-foot small.muted").inner_text() == signature
            assert bubble.locator(".bubble-foot").bounding_box()["y"] > bubble.locator(".rich").bounding_box()["y"]
            assert bubble.locator(".bubble-foot small").evaluate("e => parseFloat(getComputedStyle(e).fontSize)") < \
                bubble.locator(".rich").evaluate("e => parseFloat(getComputedStyle(e).fontSize)")
            bubble.locator(".bubble-foot button").click()
            page.wait_for_function("window.__copied !== undefined")
            assert page.evaluate("window.__copied") == answer  # copy excludes attribution
            assert page.evaluate("store.get('chat.agent')[0].text") == "HISTORIAL SIMULADO"
            assert errors == []
            screenshot_if_requested(page, f"{language}-{engine}-local-footer-synthetic")
    finally:
        local_ai.forget(791, sender)
