# ComfyUI Portable Installer for Mac (beta)

**Portable [ComfyUI](https://github.com/Comfy-Org/ComfyUI) for Macs with Apple silicon (M1 or newer), powered by [uv](https://github.com/astral-sh/uv).** It has its own Python and leaves the one of your system alone: everything stays inside one folder.

By [AcademiaSD](https://www.youtube.com/@Academia_SD) · [Español](#español) · [Windows version](https://github.com/AcademiaSD/AcademiaSD_ComfyUI-Windows-Portable-Installer) · [Linux version](https://github.com/AcademiaSD/AcademiaSD_ComfyUI-Linux-Portable-Installer)

> **Beta.** It is tested automatically on GitHub's virtual Macs (macOS 15 and 26), but not yet on a real Mac. If you try it, please [tell us how it went](https://github.com/AcademiaSD/AcademiaSD_ComfyUI-Mac-Portable-Installer/issues): model of your Mac, macOS version and whether it generates images.
>
> Community installer, not an official ComfyUI project.

### [⬇ Download ZIP](https://github.com/AcademiaSD/AcademiaSD_ComfyUI-Mac-Portable-Installer/archive/refs/heads/main.zip)

## Requirements

- Mac with Apple silicon (M1 or newer) and macOS 14 or newer. Intel Macs do not work: PyTorch no longer supports them.
- 16 GB of memory or more recommended, and 10 GB of free space plus your models.
- Git, included in Apple's command line tools. If it is missing, the installer offers to open Apple's installation window.

## Install

1. Extract the ZIP into its own folder. Avoid Desktop and Documents if you sync them with iCloud.
2. Open **Terminal**, type `cd ` (with a space), drag the folder onto the window and press Enter.
3. Run:

```bash
bash 1_install.sh
```

Start ComfyUI with a double click on `ComfyUI.command`, or with `./run_comfyui.sh`.

Run the scripts from Terminal as shown: macOS may block downloaded files that are opened with a double click.

## Files

| File | What it does |
|---|---|
| `1_install.sh` | Installs ComfyUI from scratch, with ComfyUI-Manager |
| `2_edit_model_paths.sh` | Use models from another ComfyUI, Forge, A1111 or a central folder |
| `3_launch_options.sh` | Launch options with check boxes and an AUTO button |
| `4_convert_old_comfyui.sh` | Converts or repairs an old installation (`venv` or conda) |
| `update_comfyui.sh` | Updates ComfyUI |

The editors open in your browser and only accept connections from the same Mac.

Options for scripts: `--yes` (no questions), `--gpu mps|cpu`, `--lang en|es`.
To use ComfyUI from other devices on your network: `./run_comfyui.sh --listen`. Anyone on that network will be able to use it.

## Good to know

- The GPU is used through Metal (MPS). SageAttention, Triton and the custom nodes that require CUDA (NVIDIA) do not work on a Mac.
- Functions that Metal does not have yet run on the CPU, more slowly, instead of failing.
- **macOS 26:** on GitHub's virtual Macs with macOS 26, images generated with Metal come out wrong; with macOS 15 they are correct. We do not know yet whether real Macs are affected. If your images look like noise or wrong colours, compare with `./run_comfyui.sh --cpu` (slow, but correct in our tests) and tell us.

## Convert an old installation

Close ComfyUI, extract these files **next to** your `ComfyUI` folder (not inside it) and run:

```bash
bash 4_convert_old_comfyui.sh
# with conda:
bash 4_convert_old_comfyui.sh --old-env ~/miniconda3/envs/NAME
```

Models, custom nodes, inputs, outputs and workflows are kept. The old `venv` is moved to `_old/`, not deleted, and goes back to its place if ComfyUI cannot start (the ComfyUI code update is not reverted). A conda environment is only read. This is not for ComfyUI Desktop.

---

## Español

**ComfyUI portable para Mac con chip Apple (M1 o posterior), gracias a [uv](https://github.com/astral-sh/uv).** Lleva su propio Python y no toca el del sistema: todo queda dentro de una carpeta.

> **Beta.** Se prueba automáticamente en los Mac virtuales de GitHub (macOS 15 y 26), pero todavía no en un Mac real. Si la pruebas, [cuéntanos cómo te va](https://github.com/AcademiaSD/AcademiaSD_ComfyUI-Mac-Portable-Installer/issues): modelo de Mac, versión de macOS y si genera imágenes.
>
> Instalador de la comunidad, no es un proyecto oficial de ComfyUI.

### [⬇ Descargar ZIP](https://github.com/AcademiaSD/AcademiaSD_ComfyUI-Mac-Portable-Installer/archive/refs/heads/main.zip)

### Requisitos

- Mac con chip Apple (M1 o posterior) y macOS 14 o superior. Los Mac con Intel no funcionan: PyTorch ya no es compatible con ellos.
- Se recomiendan 16 GB de memoria o más, y 10 GB libres además de tus modelos.
- Git, incluido en las herramientas de línea de comandos de Apple. Si falta, el instalador te ofrece abrir la ventana de instalación de Apple.

### Instalación

1. Descomprime el ZIP en su propia carpeta. Evita Escritorio y Documentos si los sincronizas con iCloud.
2. Abre **Terminal**, escribe `cd ` (con un espacio), arrastra la carpeta a la ventana y pulsa Intro.
3. Ejecuta:

```bash
bash 1_install.sh
```

Inicia ComfyUI con doble clic en `ComfyUI.command`, o con `./run_comfyui.sh`.

Ejecuta los scripts desde Terminal como se indica: macOS puede bloquear los archivos descargados si los abres con doble clic.

### Archivos

| Archivo | Para qué sirve |
|---|---|
| `1_install.sh` | Instala ComfyUI desde cero, con ComfyUI-Manager |
| `2_edit_model_paths.sh` | Usa los modelos de otro ComfyUI, Forge, A1111 o una carpeta central |
| `3_launch_options.sh` | Opciones de lanzamiento con casillas y botón AUTO |
| `4_convert_old_comfyui.sh` | Convierte o repara una instalación antigua (`venv` o conda) |
| `update_comfyui.sh` | Actualiza ComfyUI |

Los editores se abren en el navegador y solo aceptan conexiones del propio Mac.

Para usar ComfyUI desde otros dispositivos de tu red: `./run_comfyui.sh --listen`. Cualquiera en esa red podrá usarlo.

### Conviene saber

- La GPU se usa mediante Metal (MPS). SageAttention, Triton y los nodos que exigen CUDA (NVIDIA) no funcionan en Mac.
- Las funciones que Metal aún no tiene se ejecutan en la CPU, más despacio, en lugar de fallar.
- **macOS 26:** en los Mac virtuales de GitHub con macOS 26, las imágenes generadas con Metal salen mal; con macOS 15 salen bien. Aún no sabemos si afecta a los Mac reales. Si tus imágenes parecen ruido o tienen colores extraños, compáralas con `./run_comfyui.sh --cpu` (lento, pero correcto en nuestras pruebas) y cuéntanoslo.

### Convertir una instalación antigua

Cierra ComfyUI, descomprime estos archivos **al lado** de tu carpeta `ComfyUI` (no dentro) y ejecuta:

```bash
bash 4_convert_old_comfyui.sh
# con conda:
bash 4_convert_old_comfyui.sh --old-env ~/miniconda3/envs/NOMBRE
```

Se conservan modelos, nodos, inputs, outputs y workflows. El `venv` antiguo pasa a `_old/`, no se borra, y vuelve a su sitio si ComfyUI no puede arrancar (la actualización del código de ComfyUI no se deshace). Un entorno de conda solo se lee. No sirve para ComfyUI Desktop.
