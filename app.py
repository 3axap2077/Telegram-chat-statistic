import re
import json
from collections import Counter
from datetime import datetime
from flask import Flask, render_template, request

app = Flask(__name__)

MEDIA_LABELS = {
    "video_file": "Video Files",
    "animation": "GIFs",
    "sticker": "Stickers",
    "photo": "Photos",
    "voice_message": "Voice Messages",
    "audio_file": "Music/Audio",
    "video_message": "Video Messages (Circles)"
}

def analyze_telegram_data(data):
    stats = {
        "total_messages": 0,
        "user_counts": {},
        "media_stats": {},
        "top_words": {},
        "avg_response_time": {},
        "heatmap": {d: {h: 0 for h in range(24)} for d in range(7)},
        "avg_message_length": {},
        "most_active_day_overall": None,
        "most_active_day_per_user": {},
        "day_names": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    }

    total_day_counts = Counter()
    user_day_counts = {}
    
    messages = [m for m in data.get('messages', []) if m.get('type') == 'message']
    unique_users = {m.get('from') for m in messages if m.get('from')}
    skip_timing = len(unique_users) > 10
    user_deltas = {}

    for i, msg in enumerate(messages):
        sender = msg.get('from', 'Unknown User')
        stats["total_messages"] += 1
        stats["user_counts"][sender] = stats["user_counts"].get(sender, 0) + 1

        text = msg.get('text', "")
        if isinstance(text, list):
            text = "".join([t['text'] if isinstance(t, dict) else str(t) for t in text])
        
        #message length
        if sender not in stats["avg_message_length"]: stats["avg_message_length"][sender] = [0, 0]
        stats["avg_message_length"][sender][0] += len(str(text))
        stats["avg_message_length"][sender][1] += 1
        
        unixtime = msg.get('date_unixtime')
        if unixtime:
            dt = datetime.fromtimestamp(int(unixtime))
            date_str = dt.strftime('%Y-%m-%d')
            total_day_counts[date_str] += 1
            
            if sender not in user_day_counts: user_day_counts[sender] = Counter()
            user_day_counts[sender][date_str] += 1
            
            #Heatmap
            stats["heatmap"][dt.weekday()][dt.hour] += 1

        #word counts
        words = re.findall(r'\w+', str(text).lower())
        words = [w for w in words if len(w) >= 4]
        if sender not in stats["top_words"]: stats["top_words"][sender] = Counter()
        stats["top_words"][sender].update(words)

        media_type = msg.get('media_type')
        if media_type:
            label = MEDIA_LABELS.get(media_type, media_type.replace('_', ' ').title())
            if label not in stats["media_stats"]: stats["media_stats"][label] = {"total": 0, "by_user": {}}
            stats["media_stats"][label]["total"] += 1
            stats["media_stats"][label]["by_user"][sender] = stats["media_stats"][label]["by_user"].get(sender, 0) + 1

        if not skip_timing and i > 0:
            prev_msg = messages[i-1]
            if prev_msg.get('from') != sender:
                delta = int(msg.get('date_unixtime', 0)) - int(prev_msg.get('date_unixtime', 0))
                if 0 < delta < 43200:
                    if sender not in user_deltas: user_deltas[sender] = []
                    user_deltas[sender].append(delta)

    if total_day_counts:
        top_day = total_day_counts.most_common(1)[0]
        stats["most_active_day_overall"] = {"date": top_day[0], "count": top_day[1]}

    #peak day
    for user, counts in user_day_counts.items():
        top_user_day = counts.most_common(1)[0]
        stats["most_active_day_per_user"][user] = {"date": top_user_day[0], "count": top_user_day[1]}

    #averages
    for user, val in stats["avg_message_length"].items():
        stats["avg_message_length"][user] = round(val[0] / val[1], 1) if val[1] > 0 else 0
    
    for user in stats["top_words"]:
        stats["top_words"][user] = stats["top_words"][user].most_common(3)

    if not skip_timing:
        for user, deltas in user_deltas.items():
            avg = sum(deltas) / len(deltas)
            stats["avg_response_time"][user] = f"{int(avg//60)}m {int(avg%60)}s" if avg > 60 else f"{int(avg)}s"
            
    stats["max_heat"] = max(max(d.values()) for d in stats["heatmap"].values()) if stats["heatmap"] else 1
    return stats

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/upload', methods=['POST'])
def upload():
    file = request.files.get('file_input')
    if not file:
        return "No file uploaded", 400
    
    data = json.load(file)
    
    stats = analyze_telegram_data(data)
    
    return render_template('index.html', stats=stats)

if __name__ == '__main__':
    app.run(debug=True)