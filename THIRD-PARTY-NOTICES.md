# Third-party notices

Voice Lab installs these open-source packages from PyPI into its own Python environment. They are not changed. Their licences are kept here as the MIT licence requires.

## Chatterbox TTS 0.1.7 (chatterbox-tts), Resemble AI

Source: https://github.com/resemble-ai/chatterbox. Model weights: https://huggingface.co/ResembleAI/chatterbox (downloaded by install.ps1 from Hugging Face, same licence).

```
MIT License

Copyright (c) 2025 Resemble AI

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Perth watermarker (resemble-perth), Resemble AI

Chatterbox marks every clip it makes with Perth, an inaudible watermark that shows the audio is AI-generated. Voice Lab leaves it on. Don't remove it.

```
MIT License

Copyright (c) 2025 Resemble AI

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Other packages

PyTorch (BSD-3-Clause), torchaudio (BSD-2-Clause), NumPy and SciPy (BSD-3-Clause), soundfile (BSD-3-Clause), sounddevice (MIT), pyloudnorm (MIT), huggingface_hub (Apache-2.0) and the packages they depend on keep their own licences, installed with them in `venv\Lib\site-packages`. ffmpeg, if install.ps1 adds it, comes from winget (Gyan.FFmpeg build, GPL) and is a separate program.
