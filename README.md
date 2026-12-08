# KA17 HID Balance Research

Unofficial, reproducible research into per-channel attenuation on the FIIO KA17 (firmware V2.25). No firmware flashing or modification is required.

**[日本語の詳細報告書 / Japanese technical report](REPORT_JA.md)**

## Result

On one KA17 V2.25 under Windows 11, HID balance command `0x07` with payload `00 60` (decimal 96 in the second byte) produced subjectively inaudible left-channel output at the test level, while the right output sounded unchanged. The result is consistent with the DAC volume calculation found by static analysis: a nominal additional 48 dB attenuation, subject to the firmware's combined volume limit and mode-specific behavior. This is not verified electrical mute, nor a measured 48 dB value.

The built-in UI supports settings through 6; writing 96 is outside the manufacturer's documented operating range. Do not use this on other firmware versions or open the on-device balance menu while the nonstandard value is active. No safety or compatibility guarantee is made.

## Quick start (Windows, Python 3.11)

Open PowerShell in the extracted project directory:

```powershell
py -3.11 -m venv KA17_ENV
.\KA17_ENV\Scripts\python.exe -m pip install -r requirements.txt
.\KA17_ENV\Scripts\python.exe .\KA17_Left_Utility_JP.py --self-test
.\KA17_ENV\Scripts\python.exe .\KA17_Left_Utility_JP.py status
```

Confirm firmware V2.25 on the device. Close FIIO Control and the on-device balance menu. Stop playback, disconnect headphones, set LOW gain and minimum volume before any write.

```powershell
.\KA17_ENV\Scripts\python.exe .\KA17_Left_Utility_JP.py apply
```

Enter `APPLY` only after checking the safety conditions. The Japanese-language utility writes `00 60`, verifies readback and exits without restoring the setting. Before reconnecting headphones, confirm minimum volume and check output at low level without wearing them.

To restore:

```powershell
.\KA17_ENV\Scripts\python.exe .\KA17_Left_Utility_JP.py restore
```

Enter `RESTORE`. Readback `00 00` indicates center balance. `status` is read-only. If a write fails, stop playback and keep headphones disconnected until restoration is confirmed. The utility restricts writes to these two payloads.

Attenuation is separate from stereo-to-mono downmixing. Exclusive playback may require downmixing inside the player.

## Offline reproduction of the firmware analysis

Obtain the original V2.25 update ZIP from [FIIO](https://www.fiio.com/newsinfo/1076770.html) and extract `Fiio_KA17_xmos_dfu_V225.bin`. Do not run the updater.

```powershell
python tools/extract_v225.py path/to/Fiio_KA17_xmos_dfu_V225.bin
llvm-objdump -d --mattr=+c local-analysis/esp32c3-analysis.elf
```

The extractor checks the official binary SHA-256, reverses the nibble swap, removes a 100-byte insertion and validates the ESP image checksum and appended SHA-256. Its ELF is for analysis only, not flashing. Vendor firmware, full disassembly, raw personal logs and test audio are not distributed in this repository.

| File | Purpose |
|---|---|
| REPORT_JA.md | Full report, experimental results, caveats and references |
| KA17_Left_Utility_JP.py | Unmodified copy of utility tested on the device |
| requirements.txt | Tested dependency |
| tools/extract_v225.py | Offline extraction and analysis-only ELF generation |
| data/firmware_images.csv | Previously recovered firmware image metadata |
| data/listening_trials.csv | Qualitative results transcribed from the conversation |

## Scope and limitations

- USB Audio Class Feature Unit advertises master volume/mute, not independent channel controls, in the inspected configuration.
- The HID payload direction was established by listening, not assumed from internal variable names.
- The firmware calculation clamps the combined value to 248 in an observed path; that does not make 248 a validated balance setting.
- One unit was tested, with subjective listening and no analog voltage measurement. USB reconnection context suggests persistence, but cold power-cycle retention and WASAPI-exclusive operation were not conclusively verified.
- The report identifies DAC mute register `0x56`, but no independently controllable mute HID command has been demonstrated.

Unaffiliated with FIIO, ESS Technology or Espressif. No modified firmware is supplied. No redistribution license is asserted; the repository owner should choose applicable licensing before publication.
