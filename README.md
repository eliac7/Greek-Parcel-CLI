# Greek Parcel CLI

A command-line interface (CLI) tool for tracking parcels from various Greek courier services. Built with Python, Typer, and Rich.

## Features

- **Multi-Courier Support**: Track packages from major Greek courier companies.
- **Smart Detection**: Automatically identifies the courier based on the tracking number format.
- **Watch Mode**: Real-time polling with desktop notifications for status updates.
- **Tracking History**: Save and manage your parcels for easy status updates.
- **Rich Output**: Beautiful terminal output with tables and status indicators.
- **JSON Output**: Optional JSON output for programmatic integration (e.g., widgets, scripts).
- **Easy to Use**: Simple CLI commands for quick tracking.
- **Consistent Reliability**: Uses a configurable browser User-Agent (`GREEK_PARCEL_USER_AGENT`) and reports real network errors separately from "not found".

## Supported Couriers

The following courier services are currently supported:

- ACS (`acs`)
- Courier Center (`couriercenter`)
- EasyMail (`easymail`)
- ELTA (`elta`)
- Geniki Taxydromiki (`geniki`)
- Skroutz Last Mile (`skroutz`)
- Speedex (`speedex`)
- BoxNow (`boxnow`)

## Installation

### Prerequisites

- Python 3.9 or higher

### Install from PyPI (Recommended)

The easiest way to install Greek Parcel CLI is using pip:

```bash
pip install greek-parcel-cli
```

After installation, the `greek-parcel` command will be available globally:

```bash
# List all supported couriers
greek-parcel list

# Track a parcel (auto-detects courier)
greek-parcel track <number>

# Track with a specific courier
greek-parcel track <number> -c <courier>

# Output as JSON (for integration with scripts/widgets)
greek-parcel track <number> --json

# Track and auto-save (skip prompt)
greek-parcel track <number> --save

# Track and do NOT save (skip prompt)
greek-parcel track <number> --no-save

# List tracking history
greek-parcel history

# Assign an alias to a saved parcel
greek-parcel rename <number> "New Laptop"

# Refresh all saved parcels
greek-parcel refresh

# Watch a parcel for updates (sends desktop notification)
greek-parcel watch <number>

# Watch with custom interval (e.g., every 5 minutes)
greek-parcel watch <number> --interval 300

# Remove a parcel from history
greek-parcel forget <number>

# Show version / enable verbose logging
greek-parcel --version
greek-parcel --verbose track <number>
```

`--interval` for `watch` must be at least 30 seconds.

Automatic courier detection may send your tracking number to several matching
couriers, or to all supported couriers if none match. Use `--courier` to query
only one courier. Saved tracking numbers and aliases are stored as plain text in
`~/.greek_parcel_history.json`. On POSIX systems the file is restricted to the
owner when saved; on Windows, access depends on your account's file permissions.
Use `--no-save` to avoid writing to history.

### Install from Source

#### Using uv (Recommended)

1.  Clone the repository:

    ```bash
    git clone https://github.com/eliac7/Greek-Parcel-CLI.git
    cd Greek-Parcel-CLI
    ```

2.  Sync dependencies and create environment:
    ```bash
    uv sync
    ```

#### Using pip

1.  Clone the repository and enter the directory.
2.  Create and activate a virtual environment:
    ```bash
    python -m venv .venv
    # Windows
    .venv\Scripts\activate
    # Linux/macOS
    source .venv/bin/activate
    ```
3.  Install the package:
    ```bash
    pip install -e .
    ```

## Usage

### Using uv (No installation required)

You can run the tool directly without manual installation:

```bash
uv run greek-parcel list
uv run greek-parcel track <number>
```

### After Installation

If you installed via `pip` or `uv sync`, the `greek-parcel` command will be available:

```bash
greek-parcel list
greek-parcel track <number>
```

## Development

This project uses modern Python tooling.

1.  Install dependencies:

    ```bash
    pip install -r requirements.txt
    ```

2.  Run the CLI directly during development:
    ```bash
    python -m greek_parcel list
    python -m greek_parcel track <number>
    ```

## Adding a New Courier

Couriers are self-contained classes that inherit from `CourierTracker`
(`src/greek_parcel/trackers/base.py`). The base class owns the shared lifecycle
(fetch → parse → normalize → sort) plus HTTP helpers, status policy, response
decoding, location bookkeeping and error types. HTTP concerns (timeouts,
User-Agent, retries/backoff, per-courier throttling) live in
`trackers/http.py` (`HttpClient`), while CLI-independent orchestration lives in
`services/` (`tracking.py`, `history.py`, `watcher.py`).

To add a courier:

1. Create `src/greek_parcel/trackers/<courier>.py` with a subclass declaring
   `name`, `display_name`, `patterns` (and `not_found_statuses` if different,
   or `generic = True` when the pattern is broad and should only be used when
   no specific courier matches) and implementing two methods:
   - `fetch(tracking_number)` — perform the request via `self._get` /
     `self._post` and return the response (or `None` for a definitive HTTP
     not-found).
   - `parse(tracking_number, response)` — pure parsing with no I/O, returning
     `Package(found=False)` only for a definitive "not found" and raising
     `CourierResponseError` (via `self._require`) for unexpected markup/schema.
   Use `self._append`, `self._json`, `self._html` and
   `self._mark_delivered_if_latest`.
2. Import it and add it to `_TRACKER_CLASSES` in `trackers/registry.py`.
   Registry keys, `list`, detection patterns and the CLI all derive from the
   class, so no other file needs updating. If the courier has a text-based
   delivered marker, add it to `DELIVERY_INDICATORS` in `core/constants.py`.

Runtime settings can be overridden with environment variables:
`GREEK_PARCEL_TIMEOUT`, `GREEK_PARCEL_RETRIES`, `GREEK_PARCEL_BACKOFF`,
`GREEK_PARCEL_MIN_INTERVAL`, `GREEK_PARCEL_USER_AGENT` and
`GREEK_PARCEL_HISTORY_FILE`.

## Contributing

Contributions are welcome! This project supports multiple courier services, but I cannot verify that all of them work correctly without real tracking numbers.

### How You Can Help

- **Share Tracking Numbers**: If you have a tracking number from any supported courier that you can share (anonymized if needed), please open an issue. This helps verify that the tracking functionality works correctly.

- **Report Issues**: Found a bug or a courier that's not working? Please open an issue with details about the problem.

- **Fork and Contribute**: Feel free to fork the repository, make improvements, and submit a pull request. Whether it's fixing bugs, adding new features, or improving documentation, all contributions are appreciated!

### Getting Started

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Make your changes
4. Commit your changes (`git commit -m 'Add some amazing feature'`)
5. Push to the branch (`git push origin feature/amazing-feature`)
6. Open a Pull Request

## Acknowledgements

Special thanks to [Daniel Pikilidis](https://github.com/DanielPikilidis) and his project [Greek-Courier-API](https://github.com/DanielPikilidis/Greek-Courier-API) for providing the endpoints and selectors used in this project.

## License

[MIT License](LICENSE)
