# uniTFT Flash Tool

A small Python script that uploads a folder of files (for example `.emc` macros) to an
EA uniTFT display over USB (CDC serial). It is meant as a Linux-friendly alternative to
the Windows-only uniTFTDesigner for the upload step.

> **Status:** experimental. This tool  is highly experimental and has only been testet with the "EA uniTFTM070-BTC" model. General functionality is not testet nor guaranteed.
> The binary format of the `#FWD` command is not fully
> documented, so the upload may need adjustments for your display or firmware.
> Use `--check` to verify what was written.

## Prerequisites

1. An EA uniTFT series display (developed for the uniTFTm, connected via USB)
2. Python 3
3. [pyserial](https://pypi.org/project/pyserial/)

Install pyserial:

```bash
# Arch Linux
sudo pacman -S python-pyserial

# Other distributions / virtualenv
pip install pyserial
```

## How to Use

### Linux

1. Download `unitft_flash.py`.
2. Connect the display via USB.
3. Check that the display shows up as a serial device:

   ```bash
   ls /dev/ttyACM*
   sudo dmesg | tail
   ```

4. Make sure you may access the device. On Arch Linux serial devices belong to the
   `uucp` group; on Debian/Ubuntu it is usually `dialout`:

   ```bash
   sudo usermod -aG uucp $USER   # Arch
   # log out and back in afterwards
   ```

5. Do a dry run to see what would be sent (nothing is written to the display):

   ```bash
   python3 unitft_flash.py ./project --dry-run
   ```

6. Flash the folder, verify the files and restart the display:

   ```bash
   python3 unitft_flash.py ./project --check --restart
   ```

### Options

| Option | Description |
|---|---|
| `folder` | Folder whose files are uploaded (searched recursively) |
| `--port PORT` | Serial port (default: `/dev/ttyACM0`) |
| `--prefix NAME` | Target folder on the display, e.g. `Project` |
| `--ext .emc .txt` | Only upload files with these extensions (default: all files) |
| `--check` | Read files back after writing and compare them |
| `--restart` | Restart the display afterwards |
| `--dry-run` | Only list the files that would be sent |

### Example

```text
$ python3 unitft_flash.py ./project --ext .emc --check --restart
-> <start.emc> (165 bytes) OK
-> <btn_down.emc> (21 bytes) OK
-> <btn_up.emc> (44 bytes) OK
Restart sent (USB will reconnect)
```

## What the Tool Does

1. Aborts running macros and requests exclusive access to the interface.
2. Converts Windows line endings (`\r\n`) to `\n`.
3. Writes each file to the display's flash (`#FWO`, `#FWD`, `#FWC`) in chunks of 900 bytes.
4. Optionally reads the file back (`#FRO`, `#FRD`, `#FRC`) and compares it.
5. Releases the interface and optionally restarts the display.

Every packet consists of a type byte, a 2-byte length, the payload and a CRC16, and must
be acknowledged by the display with `0x06` (ACK).

## Troubleshooting

- **`Permission denied` on `/dev/ttyACM0`:** you are not in the `uucp` (Arch) or
  `dialout` group, or you have not logged in again since being added.
- **No `/dev/ttyACM*` device:** try another USB cable (some are charge-only) and check `dmesg`.
- **No ACK error:** the display did not acknowledge a packet. Check the port, close other
  programs using it, and see the status note above regarding `#FWD`.
- **Mismatch after `--check`:** the data read back differs from what was sent.

## License

Add a license of your choice (e.g. MIT).