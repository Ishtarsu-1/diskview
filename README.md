# diskview

See what takes up space on your disk, in your browser.

One Python file, no dependencies: runs on Linux, macOS and Windows with any Python 3.8+.

## Usage

```sh
python3 diskview.py              # scan your home folder
python3 diskview.py /            # scan a whole disk (Windows: python diskview.py C:\)
```

It scans the folder, then opens a page in your browser listing its contents from biggest to
smallest. Click a folder to go into it, and use ↑ to go back up. The top bar shows how much of the disk is used and how much is still free. Press Ctrl+C in the terminal to quit.

## How it works

- One scan at startup (`os.walk`) stores the total size of every folder, so moving between folders is instant.
- The page is served on `127.0.0.1` only, on a random port: nothing leaves your machine.
- The scan stays on the filesystem you point it at (like `du -x`) and does not follow symlinks.

## Limits

- Hard-linked files are counted once per link.
- Folders you can't read are skipped (run as admin/root to see everything).
- Very large folders show only their 500 biggest entries.
- The sizes are a snapshot: re-run to refresh.

## Tests

```sh
python3 -m unittest -v
```

## License

MIT
