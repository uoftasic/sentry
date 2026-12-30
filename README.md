# Sentry

Sentry is a hardware ransomware detector designed for TinyTapeout. It monitors a compact stream of block-level storage operations from a storage controller and extracts behavioural features such as write activity, address access patterns, request sizes, and entropy-related information.

These features are accumulated over observation windows and passed to one or more hardware classifiers, which produce ransomware suspicion scores or predictions. The project explores how much useful ransomware detection can be implemented using a small amount of ASIC area and state.

## Project Structure

```text
.
├── src/            # Verilog/SystemVerilog RTL
├── test/           # Cocotb testbenches and simulation infrastructure
│   └── unit/       # Unit tests for individual RTL modules
├── docs/           # TinyTapeout documentation
├── Makefile        # Development and testing commands
├── info.yaml       # TinyTapeout project configuration
└── README.md
```

## Setup

The easiest way to get set up is to use the devcontainer, which installs all tools needed for RTL simulation and physical design / synthesis. The following steps are for Windows. If you are using MacOS, you can ignore the WSL VS Code extension in step 1, skip steps 2-3 and continue from  step 4 in MacOS's native terminal. (have not verified Mac setup; some1 pls test it so i can remove this note)

#### 1. Install Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/)
- [Visual Studio Code](https://code.visualstudio.com/)
- VS Code **WSL** and **Dev Containers** extensions


#### 2. Install Ubuntu on WSL

WSL lets you run a Linux environment in Windows, but you still need to install a Linux distribution for Docker to use. 
In PowerShell, run:
```bash
wsl --install -d Ubuntu-24.04
```
You will then be prompted to create a username and password.


#### 3. Enable Docker WSL Integration

In Docker Desktop, go to **Settings (gear icon) > Resources > WSL Integration**. Enable integration by clicking the checkbox, and turn on the toggle for your new Linux distribution.


<img width="565" height="349" alt="image" src="https://github.com/user-attachments/assets/28941bbf-d6f4-474b-8b56-b6e504d25687" />


#### 4. Open the Dev Container

Search for and run **Ubuntu 24.04** through the start menu.

In the terminal that opens up, run the following commands to clone the repository and open the repository in vs code.
```bash
cd ~
git clone https://github.com/uoftasic/sentry.git
cd sentry
code .
```

In VS Code, open the Command Palette (`Ctrl+Shift+P`) and select **Dev Containers: Reopen in Container**. VS Code might give you a prompt/notification do this as well when the window opens.

Wait for the container to build. This may take several minutes on the first run.


#### 5. Verify the Environment

Once the container is running, open a terminal in VS Code and run:

```bash
make doctor
make test
```

The Dev Container includes the tools needed for RTL simulation and TinyTapeout's local ASIC hardening flow.

### Manual Setup

If you prefer not to use Docker, follow the manual Ubuntu/WSL installation instructions below for RTL development.

### Windows / Linux

Windows users should use **WSL2 with Ubuntu 24.04** for development. The project relies on Linux development tools such as GNU Make, Icarus Verilog, cocotb, and svlint, so native Windows development is not currently recommended. MacOS has not been tested.

#### 1. Install WSL2

Open PowerShell as Administrator and run:

```powershell
wsl --install -d Ubuntu-24.04
```

Restart your computer if prompted, then open Ubuntu 24.04 and complete the initial setup.

#### 2. Install Development Tools

Inside the Ubuntu/WSL terminal, run:

```bash
sudo apt update
sudo apt install -y git make iverilog python3 python3-pip python3-venv wget unzip cargo
```

#### 3. Clone the Repository

Clone the repository inside the WSL filesystem:

```bash
cd ~
git clone https://github.com/uoftasic/sentry.git
cd sentry
```

It is recommended to keep the repository inside the Linux filesystem, such as `~/sentry`, rather than under `/mnt/c/`.

#### 4. Create a Python Virtual Environment

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r test/requirements.txt
```

The virtual environment must be activated again when opening a new terminal:

```bash
source .venv/bin/activate
```

#### 5. Install svlint

```bash
SVLINT_VERSION="0.9.3"
SVLINT_ZIP_NAME="svlint-v${SVLINT_VERSION}-x86_64-lnx.zip"
SVLINT_ZIP_URL="https://github.com/dalance/svlint/releases/download/v${SVLINT_VERSION}/${SVLINT_ZIP_NAME}"

mkdir -p /tmp/svlint
cd /tmp/svlint
wget "${SVLINT_ZIP_URL}"
unzip "${SVLINT_ZIP_NAME}"
sudo mv bin/* /usr/local/bin/
cd ~
rm -rf /tmp/svlint

svlint --version
```

If `svlint` is not found after installation, make sure `/usr/local/bin` is included in your `PATH`.

## Testing

### Unit Tests

Unit tests check one RTL module at a time. They are written in SystemVerilog and placed under:

```text
test/unit/
```

Each unit-test filename should match the RTL module it tests. For example:

```text
src/input_receiver.sv
test/unit/test_input_receiver.sv
```

A testbench template is available under `test/unit/` and can be copied when creating a new unit test.

### Core Integration Tests

The goal is to check that `sentry_core` produces the expected predictions and block requests for a sequence of storage events. The SystemVerilog testbench in `test/integration/test_sentry_core.sv` bypasses the input receiver so it can be used for both TinyTapeout and FPGA. It currently only resets the core.

### TinyTapeout Integration Tests

The purpose of these tests is to check that the TinyTapeout build is working. These tests drive the TinyTapeout pins through `test/tb.sv`. The cocotb test in `test/test.py` currently checks that the bidirectional pins are configured as inputs and the outputs are low after reset. The same test runs on the RTL and the gate-level netlist.

## Development Commands

The root `Makefile` provides the main development and testing commands.

### Check Your Environment

Verify that the required tools are installed:

```bash
make doctor
```

### Run Tests

Run the TinyTapeout integration tests:

```bash
make test
```

Run the unit test for a specific RTL module:

```bash
make unit MODULE=<module_name>
```

Run all detected unit tests:

```bash
make unit-all
```

This reports all results and fails if any test fails or no tests are found.

Run the core integration testbench for both TinyTapeout and FPGA:

```bash
make test-core
```

Run all unit and integration tests:

```bash
make test-all
```

### Compile the RTL

Compile all `.v` and `.sv` files under `src/` using Icarus Verilog:

```bash
make compile
```

This provides a quick compilation check without running the cocotb testbenches.

### Run the Linter

Run svlint on all RTL source files:

```bash
make lint
```

### Run All Checks

Run linting, compilation, and all tests:

```bash
make check
```

This is the recommended command to run before opening a pull request.

### List Detected RTL Sources

```bash
make sources
```

The Makefile automatically detects `.v` and `.sv` files placed under `src/`.

### Clean Generated Files

```bash
make clean
```

## Adding RTL

Place new Verilog or SystemVerilog modules under:

```text
src/
```

TinyTapeout also requires source files to be added to `info.yaml`, so update the project configuration when adding new modules.

## Viewing Waveforms

Install GTKWave:

```bash
sudo apt install -y gtkwave
```

Or install Surfer:

```bash
cargo install surfer
```

Then open the waveform with:

```bash
gtkwave test/tb.fst
```

or:

```bash
surfer test/tb.fst
```

Unit-test waveforms are generated under:

```text
build/unit/test_<module_name>.fst
```
