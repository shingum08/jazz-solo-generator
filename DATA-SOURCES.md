# 데이터·음원 출처와 라이선스

## POP909 (멜로디·코드·박자)
- **무엇**: 중국 대중가요 909곡의 멜로디·보조 멜로디·피아노 반주 MIDI와 박자·코드·조성 주석.
- **제공**: Music X Lab, NYU Shanghai — https://github.com/music-x-lab/POP909-Dataset
- **라이선스**: MIT (저장소)

## POP909 구조 분석판 (형식 라벨·정렬된 멜로디)
- **무엇**: POP909를 마디선에 맞춰 정렬하고 16분음표로 양자화한 멜로디, 코드, 조성, 사람이 단 구조 라벨(`i4A4B8…`).
- **제공**: Shuqi Dai 외, "Automatic Analysis and Influence of Hierarchical Structure on Melody, Rhythm and Harmony in Popular Music" — https://github.com/Dsqvival/hierarchical-structure-analysis
- **라이선스**: MIT

## 이 저장소에 담긴 것 / 담지 않은 것
**담긴 것** (`tools/data/pop_stats.json`, `engine/pop_stats.js`): 템포·조성 분포, 구조 라벨 열(형식 템플릿), 섹션별 코드 진행·코드 전이 빈도, 마디 리듬 어휘(상위 120개, 섹션×템포), 음도·음정·끝음 분포, 반복·음역·정점 통계.
**담지 않은 것**: 원곡 멜로디 음표열, 원곡 반주, 오디오. 데이터셋의 곡들은 저작권이 있는 대중가요이므로 분포만 쓴다. 상업적으로 쓰기 전에는 법률 검토를 권장한다.

재추출:
```bash
git clone https://github.com/Dsqvival/hierarchical-structure-analysis
python3 tools/analyze_pop.py hierarchical-structure-analysis/POP909
```

## 악기 샘플
- **무엇**: General MIDI 악기별 단음 녹음(mp3). 재생할 때 브라우저가 필요한 음만 받아 쓴다(앱 파일에 포함하지 않음).
- **제공**: midi-js-soundfonts — Benjamin Gleitzman, https://github.com/gleitz/midi-js-soundfonts
- **라이선스**: FluidR3_GM — CC BY 3.0 / MusyngKite(알토 색소폰) — CC BY-SA 3.0
- **사용 악기**: acoustic_grand_piano, electric_piano_1, acoustic_guitar_nylon, electric_bass_finger, synth_bass_1, flute, alto_sax, string_ensemble_1, pad_2_warm, lead_2_sawtooth, lead_1_square, celesta, vibraphone

## 이전(재즈) 버전
v0.27.1까지 쓰던 Weimar Jazz Database(ODbL 1.0) 파생 통계는 v1.0에서 제거했다. 커밋 `d7af666`에 있다.
