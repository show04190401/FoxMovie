# 推理ミステリー ショート「洋館の宝石盗難事件 ― 犯人は誰？」

- `mystery_short.mp4` … 完成動画（縦型 1080×1920 / 30fps / 約69秒）
- `make_video.py` … 映像・ナレーション・BGM・効果音をすべて生成するスクリプト

## 再生成

```bash
sudo apt-get install -y ffmpeg open-jtalk open-jtalk-mecab-naist-jdic hts-voice-nitech-jp-atr503-m001
pip install pillow numpy
python3 make_video.py            # -> mystery_short.mp4
STILLS=1 python3 make_video.py   # 各シーンの静止画だけ build/ に書き出す（確認用）
```

脚本（セリフ・字幕・声色）はスクリプト冒頭の `BEATS` / `VOICES` を編集すれば差し替えられます。
