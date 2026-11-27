# Doc Video Editor Skill (`doc-video-editor`)

Skill de edição completa de **documentários e entrevistas em DaVinci Resolve Studio** (100% local/offline, sem necessidade de APIs pagas de transcrição), nascida de um fluxo real multicâmera (Sony Rec.709 + gravador de lapela externo + iPhone Rec.2100 HLG + trilha musical).

## O que esta skill ensina o agente a fazer

1. **Diagnóstico e Sync Multicâmera:** detectar arquivos da câmera sem áudio (`LPCM 0x00`), sincronizar gravador externo via análise visual de abertura labial (Vision) e sincronizar 2ª câmera/B-rolls e músicas por correlação cruzada de áudio (zero drift).
2. **Decupagem Narrativa e Pacing:** transcrição local word-level (`faster-whisper`), mapa de silêncios 10ms, remoção de pausas mortas e trechos técnicos, reordenação temática, **J-cuts** e alternância `A1/A2` com fades suaves, zoom punch-ins e controle rígido de duração máxima.
3. **B-Roll & 2ª Câmera Sincronizada (`V2`):** inserção sincronizada com a fala, rotação (`90°`), reenquadramento 16:9 (`SCALE_FIT` + Zoom) e cobertura visual de transições.
4. **Engenharia de Áudio & Trilha Sonora Contínua:**
   - Separação vocal/instrumental via **MDX-Net ONNX** (`UVR-MDX-NET-Inst_HQ_3.onnx`).
   - Introdução sincronizada na batida, transição gradual sem cortar sílabas da letra nem alterar o andamento para o instrumental sob a fala, cama sonora contínua para o vídeo inteiro e retorno dos vocais no encerramento sem fala.
   - Masterização de voz para microfone de lapela (HPF `75 Hz`, EQ anti-boomy e presença suave, compressão `2.1:1`, limitador lookahead com folga em `-5 dBFS` sem clipping) + **Voice Isolation por IA do DaVinci Resolve Studio** (`amount ~50`) para remover ruídos impulsivos (aves/galinhas, trânsito).
5. **Color Grading Cross-Camera (`Sony Rec.709` + `iPhone Rec.2100 HLG`):**
   - Geração de LUT 3D real (`33x33x33 .cube`) com conversão `BT.2020 HLG -> Rec.709` (matriz `3x3` + curva inversa HLG + roll-off de altas luzes) para eliminar aspecto lavado e amarelado do iPhone em projetos `davinciYRGB`.
   - Igualação automática por clipe via ROIs de parede neutra com proteção anti-estouro (`0%` clipping) e auditoria visual obrigatória por stills exportados do Resolve.

## Pré-requisitos

- **DaVinci Resolve Studio** (scripting externo habilitado)
- **Python 3.9+** com: `av`, `numpy`, `faster-whisper`, `onnxruntime`, `huggingface_hub`
- macOS / Linux / Windows (com caminhos do Resolve ajustados para o SO)

## Instalação

### Antigravity (Global)
```bash
mkdir -p ~/.gemini/config/skills
cp -R skills/doc-video-editor ~/.gemini/config/skills/
```

### Por Workspace / Projeto (`.agents/skills/` ou `.claude/skills/`)
```bash
mkdir -p .agents/skills
cp -R skills/doc-video-editor .agents/skills/
```

## Uso

Com o DaVinci Resolve Studio aberto no projeto:
1. Peça: *"Faça a decupagem e montagem documental deste projeto usando a skill doc-video-editor."*
2. Informe os arquivos (câmera principal, gravador externo, clipes B-roll/2ª câmera de celular, foto de referência de cor e música de abertura/trilha) e a duração máxima desejada.
3. Dê feedbacks em linguagem natural; o agente reajusta `keep.json`, stems, LUT/CDLs e valida visualmente via stills antes de reportar.
