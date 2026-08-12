## Local Gradio Demo

1. Set up the environment:

  ```
  conda create --name notagen python=3.10
  conda activate notagen
  conda install pytorch==2.3.0 pytorch-cuda=11.8 -c pytorch -c nvidia
  pip install accelerate
  pip install optimum
  pip install -r requirements.txt
  ```

2. Download [NotaGen-X](https://huggingface.co/ElectricAlexis/NotaGen/blob/main/weights_notagenx_p_size_16_p_length_1024_p_layers_20_h_size_1280.pth) and put it under ```gradio/```.

3. run ```demo.py```:

  ```
  cd gradio/
  python demo.py
  ```

4. Then you can view the demo page at 0.0.0.0:7861.

  <p align="center">
  <img src="illustration.png" alt="NotaGen Gradio Demo">
  </p>
  
  You can choose period, composer, and instrumentation as a prompt combination for NotaGen's conditional generation. After generation completes, you can save the ABC notation and MusicXML files locally.
  
  It is with some regret that the current combination of prompts is limited to 112, which is constrained by the number of pieces of music under each prompt in the fine-tuning dataset. We hope to expand the combinations and forms of prompts in the future.

## Audio-conditioned music covers

`music_cover.py` provides a standalone client for generating a cover from a reference audio URL or local file. It supports both service regions, URL or hex output, and the available MP3, WAV, and PCM audio formats.

Set your API key, then run a cover request:

```
export MINIMAX_API_KEY="your-api-key"
python music_cover.py \
  --audio-file reference.wav \
  --duration-seconds 30 \
  --prompt "Turn this recording into an orchestral arrangement"
```

Use `--region cn_zh` for the China endpoint. Use `--output-format hex --audio-format wav --output cover.wav` to save hex audio as a local file. Reference audio must be 6 to 360 seconds and no larger than 50 MB.
