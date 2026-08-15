"""
Top-level packaging for the techno-economic model.

Installs `methane_catalytic_pyrolysis_model` (and its subpackages) so the model
can be imported as `from methane_catalytic_pyrolysis_model.core.thermodynamics
import ...` from anywhere:

    pip install -e .

The dashboard's own dependencies live in requirements.txt — the pins below cover
only what the model package itself needs when imported as a library.
"""

from setuptools import setup, find_packages

setup(
    name='methane-catalytic-pyrolysis-model',
    version='1.0.0',
    description=(
        'Techno-economic model for methane catalytic pyrolysis coupled to '
        'H2-DRI/EAF steelmaking'
    ),
    packages=find_packages(
        include=['methane_catalytic_pyrolysis_model',
                 'methane_catalytic_pyrolysis_model.*'],
    ),
    python_requires='>=3.10',
    install_requires=[
        'numpy>=1.26',
        'scipy>=1.11',
        'pandas>=2.0',
        'matplotlib>=3.7',
        'pyyaml>=6.0',
        'numpy-financial>=1.0',
    ],
)
