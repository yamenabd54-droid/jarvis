"""
mpt_dialogue_runner.py - render a pre-voiced dialogue through MoneyPrinterTurbo's own pipeline.

Runs with MoneyPrinterTurbo's venv Python, working dir = MoneyPrinterTurbo folder (jarvis_toolkit starts it):
    venv\\Scripts\\python.exe C:\\Users\\yamen\\Jarvis\\mpt_dialogue_runner.py <job.json>

job.json = {"task_id", "params": {VideoParams fields}, "audio": dialogue_final.mp3, "subtitles": dialogue_final.srt}

No MoneyPrinterTurbo file or config.toml is changed. Only for this one process:
  generate_audio    -> returns our merged multi-voice audio (no single-voice TTS)
  generate_subtitle -> returns our exact SRT (MPT would otherwise skip subtitles for custom audio)
Everything else (stock clips, Arabic subtitle style, BGM, ffmpeg render) is MoneyPrinterTurbo's normal code.
Progress goes to storage/tasks/<id>/jarvis_state.json (state 4 processing, 1 complete, -1 failed) for the watcher.
"""
import json, os, shutil, sys, traceback

ROOT = os.getcwd()
sys.path.insert(0, ROOT)


def main(job_path):
    job = json.load(open(job_path, encoding="utf-8"))
    tid = job["task_id"]
    from app.models.schema import VideoParams
    from app.services import task as tm
    from app.services import state as sm
    from app.services import voice
    from app.utils import utils

    tdir = utils.task_dir(tid)
    os.makedirs(tdir, exist_ok=True)
    state_file = os.path.join(tdir, "jarvis_state.json")

    def put(**kw):
        cur = {}
        if os.path.exists(state_file):
            try:
                cur = json.load(open(state_file, encoding="utf-8"))
            except Exception:
                pass
        cur.update({k: v for k, v in kw.items() if k in ("state", "progress", "error")})
        json.dump(cur, open(state_file, "w", encoding="utf-8"))

    put(state=4, progress=1)
    audio = os.path.join(tdir, "audio.mp3")
    srt = os.path.join(tdir, "dialogue.srt")
    shutil.copyfile(job["audio"], audio)
    shutil.copyfile(job["subtitles"], srt)

    def dialogue_audio(task_id, params, video_script, **_):
        return audio, voice.get_audio_duration(audio), None

    def dialogue_subtitle(task_id, params, video_script, sub_maker, audio_file):
        if not params.subtitle_enabled:
            return ""
        final = os.path.join(tdir, "subtitle.srt")
        shutil.copyfile(srt, final)
        return final

    tm.generate_audio = dialogue_audio
    tm.generate_subtitle = dialogue_subtitle
    real_update = sm.state.update_task

    def update_task(task_id, state=None, progress=0, **kw):
        put(state=state, progress=progress, error=kw.get("error"))
        return real_update(task_id, state=state, progress=progress, **kw)

    sm.state.update_task = update_task

    params = VideoParams(**job["params"])
    params.custom_audio_file = audio
    try:
        res = tm.start(tid, params, stop_at="video")
        videos = (res or {}).get("videos") if isinstance(res, dict) else None
        if videos:
            put(state=1, progress=100)
        else:
            put(state=-1, error="no video produced: %s" % str(res)[:300])
    except Exception as e:
        put(state=-1, error="%s: %s" % (type(e).__name__, str(e)[:300]))
        traceback.print_exc()


if __name__ == "__main__":
    main(sys.argv[1])
