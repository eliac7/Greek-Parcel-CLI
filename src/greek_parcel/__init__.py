from importlib.metadata import version, PackageNotFoundError

try:
    __version__ = version("greek-parcel-cli")
except PackageNotFoundError:
    # Fallback for development/editable installs
    __version__ = "0.0.0-dev"
