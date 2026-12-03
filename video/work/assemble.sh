#!/bin/bash
# Assemble the SlopGate demo video from recorded frames + flite audio.
# Audio durations are the measured flite outputs (see make_audio.py);
# frame counts are counted live from frames/$s/ so a re-record never
# leaves a stale count behind. Each segment is padded (cloned last
# frame) to audio + 0.8s. Fails if the total reaches 180s (3 minutes).
set -e
W=~/workspace/slopgate/video/work
cd $W
declare -A AUD=( [s1]=35.85 [s2]=33.51 [s3]=30.21 [s4]=23.48 [s5]=27.27 [s6]=22.04 )
for s in s1 s2 s3 s4 s5 s6; do
  FRAMES=$(ls frames/$s/*.jpg 2>/dev/null | wc -l)
  if [ "$FRAMES" -lt 50 ]; then echo "FATAL: $s has only $FRAMES frames — record it first (node record.js $s)"; exit 1; fi
  D=$(python3 -c "print(${AUD[$s]}+0.8)")
  V=$(python3 -c "print($FRAMES/10.0)")
  PAD=$(python3 -c "print(max(0.0, $D-$V))")
  echo "== $s frames=$FRAMES video=$V audio=${AUD[$s]} target=$D pad=$PAD"
  ffmpeg -y -v error -framerate 10 -pattern_type glob -i "frames/$s/*.jpg" \
    -vf "tpad=stop_mode=clone:stop_duration=$PAD,trim=0:$D,settb=AVTB,fps=10" \
    -c:v libx264 -pix_fmt yuv420p -r 10 segs/${s}_v.mp4
  ffmpeg -y -v error -i segs/${s}_v.mp4 -i audio/$s.wav \
    -filter_complex "[0:v]subtitles=subs/$s.srt:force_style='FontName=DejaVu Sans,FontSize=9,PrimaryColour=&HFFFFFF&,OutlineColour=&H000000&,BackColour=&H80000000&,BorderStyle=4,Outline=1,Shadow=0,Alignment=2,MarginV=16'[v]" \
    -map "[v]" -map 1:a -af "apad=whole_dur=$D" -c:v libx264 -c:a aac -b:a 128k -t $D segs/$s.mp4
  echo -n "$s frames: "; ffprobe -v error -count_frames -select_streams v:0 -show_entries stream=nb_read_frames -of csv=p=0 segs/$s.mp4
done
printf "file 'segs/s1.mp4'\nfile 'segs/s2.mp4'\nfile 'segs/s3.mp4'\nfile 'segs/s4.mp4'\nfile 'segs/s5.mp4'\nfile 'segs/s6.mp4'\n" > concat.txt
ffmpeg -y -v error -f concat -safe 0 -i concat.txt -c copy ~/workspace/slopgate/video/slopgate-demo.mp4
TOTAL=$(ffprobe -v error -show_entries format=duration -of csv=p=0 ~/workspace/slopgate/video/slopgate-demo.mp4)
echo "TOTAL duration: ${TOTAL}s (limit 180s)"
python3 -c "import sys; sys.exit(0 if float('$TOTAL') < 180 else 1)" || { echo "FATAL: video is ${TOTAL}s, over the 3-minute limit"; exit 1; }
ffprobe -v error -show_entries format=duration,size -of default=noprint_wrappers=1 ~/workspace/slopgate/video/slopgate-demo.mp4
