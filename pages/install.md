title: Install BSGen 2
desc: Install BSGen 2 on Windows or Linux, and what it needs.

## What it needs

| | |
|---|---|
| System | Windows 10 or 11, or Linux. It hasn't been tested on a Mac. |
| Disk | About 10 GB, more if you download maps to train on |
| Graphics card | NVIDIA, used by itself. 8 GB of memory is enough for maps and training. It works without one, only slower. |
| Browser | Any current one. The 3D preview needs WebGPU, so use Chrome or Edge for that. |

## Windows, the easy way

1. Download [BSGen-2-Setup.exe](https://bsgen2.beatvault.co.uk/BSGen-2-Setup.exe) (13 MB).
2. Double-click it. It isn't signed, so Windows may say it protected your PC. Choose **More info**, then **Run anyway**.
3. Start **BSGen 2** from the desktop or the Start menu.

It brings its own Python and needs no Git, no terminal and no administrator rights. The first start downloads what the app needs, mostly PyTorch for your graphics card, which takes a while. Then the app opens in your browser.

Running the installer again repairs and updates the app. Your maps, models and settings stay.

## Windows, with the terminal

You need [Git](https://git-scm.com/downloads) and [Python 3.10 or newer](https://www.python.org/downloads/). If you have neither, run these and open a new terminal afterwards:

```bash
winget install Git.Git
```

```bash
winget install Python.Python.3.12
```

Then, where the app should live:

```bash
git clone https://github.com/TSFAlex1/bsgen-2.git
cd bsgen-2
start.bat
```

In PowerShell the last line is `.\start.bat`. Next time, double-click `start.bat`.

## Linux

```bash
git clone https://github.com/TSFAlex1/bsgen-2.git
cd bsgen-2
./start.sh
```

On Ubuntu and Debian, Git and Python come with:

```bash
sudo apt install git python3 python3-venv
```

## What happens at the first start

The app sets up a private Python environment in the folder `.venv`, installs PyTorch (the build for your card, if there is one) and a few packages, and then opens `http://127.0.0.1:7860`. The released bsgen 1.5 models are downloaded from Hugging Face when they are first needed. After that it starts in seconds and makes maps without the internet, apart from [looking up covers](privacy).

It only listens on your own computer. To use it from a phone, see [Phone and Quest](phone).

## Google Colab

No graphics card? See [Google Colab](colab). For a Quest 3 or 3S there is [an app](quest).

## Update

Open **More**, then **About**. The app looks for a newer version there; press **Update**, then **Restart**. The page opens again by itself. An update waits until nothing is being made or trained, and never touches files you changed yourself.

## Remove

- **Installed with the setup file**: remove BSGen 2 under Apps in Windows' settings. It asks before it deletes your maps and models.
- **From the repository**: delete the `bsgen-2` folder. Keep the `workspace` folder in it first if you want your maps, models and settings.
