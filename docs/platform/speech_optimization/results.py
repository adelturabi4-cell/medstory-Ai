from pathlib import Path
from statistics import mean
import json,hashlib
from analysis_util import read,save
root=Path(__file__).resolve().parent
src=root.parents[2]/'hakathons/MedStory-VideoEngine/src'
for name in ['voice.py','azure_batch.py']:
    assert (src/name).read_bytes()==(root/name).read_bytes()
rows=[]
for case in read(root/'reports/cases.json'):
    id=case['id']
    lang=case['lang']
    original=None
    for mode in ('original','optimized','production'):
        directory=root/id/mode
        r=read(directory/'result.json')
        q=read(directory/'quality.json')
        track=read(directory/f'media/timing-{lang}.json')
        phrases=[(c['scene_id'],c['text'],c['spoken']) for c in track['cues']]
        if original is None:
            original=phrases
        assert original==phrases
        assert r['requests']==(len(phrases) if mode=='original' else 1)
        assert r['provider']=='azure'
        assert len(track['scenes'])==7
        assert sum(s['end_frame']-s['start_frame'] for s in track['scenes'])==r['frames']
        assert q['source_verified'] and q['other_case_markers_absent']
        for kind in ('audio','video'):
            assert hashlib.sha256((root/r[kind]).read_bytes()).hexdigest()==r['media'][kind]['sha256']
        if mode=='production':
            offsets=r['azure_events'][0]['offsets']
            for cue,a,b in zip(track['cues'],offsets,offsets[1:]):
                pad=.24 if cue['text'].endswith(('.','?','؟')) else .085
                assert cue['end']-cue['start']==b-a+int((.06+pad)*48000)
        rows.append({**{k:r[k] for k in ('id','language','mode','audio_s','video_s','end_to_end_s','requests','frames','cues','duration_s','voice','encoder','video','audio','subtitles','transcript')},'quality':q})
save(root/'results.json',rows)
doc=['# Azure Speech optimization','Two new fictional native PDFs were processed through the experimental CUDA checkpoint and simulated review. Each run started with a separate empty narration cache, cleared patient graphics caches and a fresh video output. The renderer retained the existing offline library. Human decision time and model initialization were excluded. The same local worker and FFmpeg h264_qsv encoder produced every MP4. The English case covered type 2 diabetes and the Arabic case covered chronic kidney disease.',
'## Measured results',
'| Case | Path | Speech (s) | Video generation (s) | End to end (s) | Azure requests | Duration (s) | Media |',
'|---|---|---:|---:|---:|---:|---:|---|']
for r in rows:
    doc.append(f'| {r["language"].upper()} | {r["mode"]} | {r["audio_s"]:.6f} | {r["video_s"]:.6f} | {r["end_to_end_s"]:.6f} | {r["requests"]} | {r["duration_s"]:.3f} | [MP4]({r["video"]}) · [WAV]({r["audio"]}) · [SRT]({r["subtitles"]}) |')
doc.extend(['','The optimized trial tested the SSML provider with existing phrase assembly. Production tested the final implementation before installation. Both used one request per report. Speech time includes cache handling, rate limiting, concurrent synthesis when applicable, WAV assembly and subtitle output. End-to-end time runs from opening the report through full validation. The original runs each crossed the rolling 18-request limit. The production speech mean was 7.194796 seconds, down from 61.169854 seconds. The production end-to-end mean was 75.401145 seconds, down from 107.763222 seconds. Only the English trial reached the 60-second target. Rendering varied substantially across runs.',
'## Verification',
'All six videos passed full frame and audio decoding, subtitle extraction and timestamp comparison. The approved text, pronunciation inputs, cue order, scene IDs, voices, values and units matched across all three paths. Each production cue duration equaled the corresponding Azure bookmark interval plus existing padding. Every cue contained audio, and decoded AAC matched its source WAV with correlation above 0.9998. The longer durations reflect the 200 ms SSML separation and differences in Azure timing. The same renderer used the resulting sample counts for scene boundaries, animation and transitions. No clinical or pronunciation listening assessment was performed.',
'The production path validates ordered bookmarks, word events, PCM length and signal before caching. The original 18-request rolling limit applies to batches and individual calls. Oversized or failed batches use the original phrase worker. Setting MEDSTORY_AZURE_BATCH=0 selects the original path. The existing Piper fallback remains available. A simulated incomplete batch followed by individual request failures produced valid local Piper audio in both languages. Replaying populated caches made zero provider calls.',
'Four existing provider failure tests fail on both versions because the worker fixture omits source.fictional. All five failure cases passed in a temporary copy with that field supplied. The engine tests and service contract were left intact.',
'## Evidence',
'[English report](reports/R1.pdf) · [Arabic report](reports/R2.pdf) · [Results](results.json) · [Original speech source](voice.original) · [Installed batch source](azure_batch.py) · [Installed voice source](voice.py)'])
(root/'RESULTS.md').write_text('\n'.join(doc),'utf8')
print('Verified',len(rows),'videos')
