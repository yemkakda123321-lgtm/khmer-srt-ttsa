import streamlit as st
import asyncio
import edge_tts
import os
import re
import io
from moviepy.editor import AudioFileClip, CompositeAudioClip
from datetime import datetime
from threading import Thread

# មុខងារសម្រាប់រត់ Async ក្នុង Thread (ដោះស្រាយ Runtime Error)
def run_async_in_thread(coro):
    new_loop = asyncio.new_event_loop()
    def start_loop(loop):
        asyncio.set_event_loop(loop)
        loop.run_forever()
    t = Thread(target=start_loop, args=(new_loop,))
    t.start()
    future = asyncio.run_coroutine_threadsafe(coro, new_loop)
    result = future.result()
    new_loop.call_soon_threadsafe(new_loop.stop)
    t.join()
    return result

def srt_time_to_seconds(time_str):
    time_obj = datetime.strptime(time_str.strip().replace(',', '.'), '%H:%M:%S.%f')
    return time_obj.hour * 3600 + time_obj.minute * 60 + time_obj.second + time_obj.microsecond / 1000000

def parse_srt(srt_text):
    pattern = r'(\d+)\n(\d{2}:\d{2}:\d{2},\d{3}) --> (\d{2}:\d{2}:\d{2},\d{3})\n(.*?)(?=\n\n|\Z)'
    matches = re.findall(pattern, srt_text, re.DOTALL)
    return [{"start": srt_time_to_seconds(m[1]), "text": m[3].replace('\n', ' ').strip()} for m in matches]

async def get_audio_data(text, voice):
    # កំណត់ rate=+10% ដើម្បីឱ្យអានរាងរហ័សបន្តិច ជៀសវាងសំឡេងជាន់គ្នា
    communicate = edge_tts.Communicate(text, voice, rate="+10%")
    audio_data = b""
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            audio_data += chunk["data"]
    return audio_data

async def process_all(srt_data, voice):
    tasks = [get_audio_data(item["text"], voice) for item in srt_data]
    return await asyncio.gather(*tasks)

# --- UI Layout ---
st.set_page_config(page_title="SH DRAMA STUDIO PRO", layout="wide")
st.title("🎭 Khmer AI Voice Sync (Streamlit Version)")
st.write("កម្មវិធីបំប្លែង SRT ទៅជាសំឡេងខ្មែរ និង Sync នាទីស្វ័យប្រវត្តិ")

srt_input = st.text_area("បញ្ចូល SRT របស់អ្នកនៅទីនេះ", height=300, placeholder="1\n00:00:01,000 --> 00:00:03,000\nសួស្តីបងប្អូនទាំងអស់គ្នា...")
selected_voice = st.selectbox("ជ្រើសរើសសំឡេង", ["km-KH-PisethNeural", "km-KH-SreymomNeural"])

if st.button("🚀 ចាប់ផ្តើមបំប្លែង"):
    if srt_input.strip():
        srt_data = parse_srt(srt_input)
        if srt_data:
            with st.spinner("កំពុងដំណើរការ... សូមរង់ចាំ"):
                # ១. ទាញយកសំឡេងពី AI
                audio_bytes_list = run_async_in_thread(process_all(srt_data, selected_voice))
                
                clips = []
                temp_files = []
                
                # ២. បង្កើត File បណ្ដោះអាសន្ន និងផ្ដុំម៉ោង
                for i, (item, audio_bytes) in enumerate(zip(srt_data, audio_bytes_list)):
                    if audio_bytes:
                        fname = f"temp_{i}.mp3"
                        with open(fname, "wb") as f:
                            f.write(audio_bytes)
                        temp_files.append(fname)
                        
                        clip = AudioFileClip(fname).set_start(item["start"])
                        clips.append(clip)
                
                # ៣. បង្កើត File រួមជា MP3
                if clips:
                    final_audio = CompositeAudioClip(clips)
                    output_name = "sh_drama_final.mp3"
                    final_audio.write_audiofile(output_name, fps=44100, logger=None)
                    
                    with open(output_name, "rb") as f:
                        st.success("✅ ការបំប្លែងជោគជ័យ!")
                        st.audio(f.read())
                        st.download_button("ទាញយក MP3", f, file_name=output_name)
                    
                    # លុបចោលដើម្បីកុំឱ្យធ្ងន់ Server
                    final_audio.close()
                    for c in clips: c.close()
                    for f in temp_files: 
                        if os.path.exists(f): os.remove(f)
                    if os.path.exists(output_name): os.remove(output_name)
        else:
            st.error("ទម្រង់ SRT មិនត្រឹមត្រូវ! សូមពិនិត្យមើលនាទីឡើងវិញ។")
    else:
        st.warning("សូមបញ្ចូល SRT ជាមុនសិន!")