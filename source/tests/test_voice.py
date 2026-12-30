"""الصوت لا يتأخر أبدًا: حد أقصى لانتظار Fish، ثم الاحتياطي."""
import asyncio
import time

THREE = "الجملة الأولى هنا. والجملة الثانية هنا. والجملة الثالثة هنا."


async def test_slow_fish_replaced_by_backup(make, mock):
    mock.tts_delay = 4
    mock.default_reply = THREE
    c = await (await make())()
    t = time.monotonic()
    await c.send("text", text="احكيلي حاجة")
    await c.wait("audio_chunk", timeout=3)
    assert time.monotonic() - t < 2.3
    await c.wait("audio_end")
    assert mock.backup == ["الجملة الأولى هنا.", "والجملة الثانية هنا.", "والجملة الثالثة هنا."]
    n = sum(e["type"] == "audio_chunk" for e in c.events)
    await asyncio.sleep(3.5)  # صوت Fish المتأخر لا يصل أبدًا
    assert sum(e["type"] == "audio_chunk" for e in c.events) == n == 3
    assert not [e for e in c.events if e["type"] == "error"]


async def test_after_slowness_backup_starts_at_once(make, mock):
    connect = await make()
    connect.core.health.miss(certain=True)
    c = await connect()
    t = time.monotonic()
    await c.send("text", text="احكيلي حاجة")
    await c.wait("audio_chunk")
    assert time.monotonic() - t < 0.7 and mock.backup and not mock.spoken


async def test_fast_fish_keeps_jarvis_voice(make, mock):
    mock.default_reply = THREE
    c = await (await make())()
    await c.send("text", text="احكيلي حاجة")
    await c.wait("audio_end")
    assert mock.spoken == ["الجملة الأولى هنا.", "والجملة الثانية هنا.", "والجملة الثالثة هنا."] and not mock.backup


async def test_stall_in_the_middle_resumes_from_same_sentence(make, mock):
    mock.default_reply = THREE
    mock.slow_text = "الثالثة"
    c = await (await make())()
    await c.send("text", text="احكيلي حاجة")
    await c.wait("audio_end", timeout=6)
    assert mock.backup == ["والجملة الثالثة هنا."]


async def test_no_credit_uses_backup_and_says_so(make, mock):
    mock.ws_status = 402
    c = await (await make())()
    await c.send("text", text="احكيلي حاجة")
    await c.wait("audio_end")
    e = await c.wait("error")
    assert "الاحتياطي" in e["message"] and "رصيد" in e["message"]


async def test_both_voices_down_still_answers_in_text(make, mock):
    mock.ws_status, mock.backup_down = 402, True
    c = await (await make())()
    await c.send("text", text="احكيلي حاجة")
    await c.wait("error")
    assert c.text() == mock.default_reply


async def test_works_without_fish_key(make, mock):
    c = await (await make(fish_api_key="", fish_voice_id=""))()
    await c.send("text", text="احكيلي حاجة")
    await c.wait("audio_end")
    assert mock.backup


async def test_switches_to_faster_free_model(make, mock):
    connect = await make()
    core = connect.core
    core.health.miss(certain=True)
    await core.phrases._try_other(lambda: False)
    assert core.fish.model == "s2.1-pro-free" and core.health.good
    core.health.miss(certain=True)
    core.phrases.next_try, mock.tts_delay = 0, 2
    await core.phrases._try_other(lambda: False)
    assert core.fish.model == "s2.1-pro-free"  # الآخر بطيء أيضًا: نبقى مكاننا


async def test_background_measures_speed_and_saves_wanted_lines(make, mock):
    connect = await make()
    p = connect.core.phrases
    p.wanted = ["فتحت ستيم."]
    assert await p._make("فتحت ستيم.") and p.get("فتحت ستيم.")
    assert connect.core.health.good
    mock.tts_delay = 2
    task = asyncio.create_task(p._make("فتحت لعبة."))
    await asyncio.sleep(1.8)
    assert not connect.core.health.good
    await task
    assert p.get("فتحت لعبة.")  # البطء لا يمنع حفظها لتُشغَّل فورًا لاحقًا
