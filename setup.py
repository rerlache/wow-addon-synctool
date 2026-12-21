"""Setup configuration for WoW Addon SyncTool."""

from setuptools import setup, find_packages

with open("README.md", "r", encoding="utf-8") as f:
    long_description = f.read()

with open("requirements.txt", "r", encoding="utf-8") as f:
    requirements = [line.strip() for line in f if line.strip() and not line.startswith("#")]

setup(
    name="wow-addon-synctool",
    version="0.1.0",
    description="Windows system tray companion for syncing WoW addon data to web portals",
    long_description=long_description,
    long_description_content_type="text/markdown",
    author="Rerlache",
    url="https://github.com/rerlache/wow-addon-synctool",
    license="MIT",
    py_modules=["app", "sync", "lua_data", "windows"],
    python_requires=">=3.11",
    install_requires=requirements,
    entry_points={
        "console_scripts": [
            "synctool=app:main",
        ],
    },
    classifiers=[
        "Development Status :: 3 - Alpha",
        "Environment :: Console",
        "Intended Audience :: End Users/Desktop",
        "License :: OSI Approved :: MIT License",
        "Natural Language :: English",
        "Natural Language :: German",
        "Operating System :: Microsoft :: Windows",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Programming Language :: Python :: 3.13",
        "Topic :: Games/Entertainment :: Role-Playing (MUD)",
    ],
)
