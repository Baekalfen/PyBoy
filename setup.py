import multiprocessing
import os
import platform
import re
import sys
from multiprocessing import cpu_count
import numpy as np

from setuptools import Extension, setup

CYTHON = platform.python_implementation() == "CPython"
ROOT_DIR = "pyboy"
DEBUG = bool(os.getenv("GITHUB_ACTIONS"))


def versioned_long_description():
    # The README refers to images on the 'master' branch, which would follow unreleased
    # changes on PyPI. Rewrite them to the tag of the version being released.
    with open("pyproject.toml") as f:
        version = re.search(r'^version = "(.+)"', f.read(), re.MULTILINE).group(1)
    with open("README.md", encoding="utf-8") as f:
        return f.read().replace(
            "https://raw.githubusercontent.com/Baekalfen/PyBoy/master/",
            f"https://raw.githubusercontent.com/Baekalfen/PyBoy/v{version}/",
        )


if not CYTHON:
    setup(
        long_description=versioned_long_description(),
        long_description_content_type="text/markdown",
    )
    exit(0)

from Cython.Build import cythonize  # noqa
from Cython.Compiler import DebugFlags, Errors  # noqa
from Cython.Distutils import build_ext as _build_ext  # noqa


def patched_error(position, message):
    if message == "Python object cannot be passed as a varargs parameter":
        # We ignore this error to pass PyObject* to logging
        return
    else:
        # print("Errors.error:", repr(position), repr(message)) ###
        if position is None:
            raise Errors.InternalError(message)
        err = Errors.CompileError(position, message)
        if DebugFlags.debug_exception_on_error:
            raise Exception(err)  # debug
        Errors.report_error(err)
        return err


Errors.error = patched_error


class build_ext(_build_ext):
    def initialize_options(self):
        super().initialize_options()
        # This is only for Cythonize. See finalize_options.
        if sys.platform == "win32":
            thread_count = 0  # Disables multiprocessing
        else:
            thread_count = cpu_count()

        # Fixing issue with nthreads in Cython
        if ((3, 8) <= sys.version_info[:2] and sys.platform == "darwin") or (
            (3, 14) <= sys.version_info[:2] and sys.platform == "linux"
        ):
            multiprocessing.set_start_method("fork", force=True)

        cflags = ["-O3"]
        if not DEBUG:
            cflags.append("-DCYTHON_WITHOUT_ASSERTIONS")
        # NOTE: For performance. Check if other platforms need an equivalent change.
        if sys.platform == "darwin":
            cflags.append("-DCYTHON_INLINE=inline __attribute__ ((__unused__)) __attribute__((always_inline))")

        py_pxd_files = prep_pxd_py_files()
        cythonize_files = [
            Extension(
                src.split(".")[0].replace(os.sep, "."),
                [src],
                extra_compile_args=cflags,
                extra_link_args=[] if DEBUG else ["-s", "-w"],
                include_dirs=[np.get_include()],
            )
            for src in py_pxd_files
        ]
        shared_utility_name = "pyboy._cython_utility"
        cythonize_files.append(
            Extension(
                shared_utility_name,
                [os.path.join(ROOT_DIR, "_cython_utility.c")],
                extra_compile_args=cflags,
                extra_link_args=[] if DEBUG else ["-s", "-w"],
                include_dirs=[np.get_include()],
            )
        )
        self.distribution.ext_modules = cythonize(
            cythonize_files,
            nthreads=thread_count,
            annotate=False,
            gdb_debug=False,
            language_level=3,
            shared_utility_qualified_name=shared_utility_name,
            compiler_directives={
                "boundscheck": False,
                "cdivision": True,
                "cdivision_warnings": False,
                "infer_types": True,
                "initializedcheck": False,
                "nonecheck": False,
                "overflowcheck": False,
                # "profile" : True,
                "wraparound": False,
                "legacy_implicit_noexcept": True,
            },
        )

    def finalize_options(self):
        # Use '-j' on the commandline to specify parallelism. Otherwise auto-detect.
        if getattr(self, "parallel", None) is None:
            self.parallel = cpu_count()
        super().finalize_options()


def prep_pxd_py_files():
    # Triton JIT inspects Python function source and cannot compile Cython functions.
    ignore_py_files = ["__main__.py", "manager_gen.py", "opcodes_gen.py", "conftest.py", "torch_cuda.py"]
    # Cython doesn't trigger a recompile on .py files, where only the .pxd file has changed. So we fix this here.
    # We also yield the py_files that have a .pxd file, as we feed these into the cythonize call.
    for root, dirs, files in os.walk(ROOT_DIR):
        for f in files:
            if os.path.splitext(f)[1] in [".py", ".pyx"] and f not in ignore_py_files:
                yield os.path.join(root, f)
            if os.path.splitext(f)[1] == ".pxd":
                py_file = os.path.join(root, os.path.splitext(f)[0]) + ".py"
                if os.path.isfile(py_file):
                    if os.path.getmtime(os.path.join(root, f)) > os.path.getmtime(py_file):
                        os.utime(py_file)


setup(
    cmdclass={
        "build_ext": build_ext,
    },
    ext_modules=[Extension("", [""])],  # Added to trigger a binary wheel
    long_description=versioned_long_description(),
    long_description_content_type="text/markdown",
)
