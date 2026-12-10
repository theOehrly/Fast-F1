.. _installing_for_devs:

=====================================
Setting up FastF1 for development
=====================================

.. _tox-usage:

Using tox
================================

To facilitate the deployment of python's virtual environment `venv`_, `tox <https://tox.wiki>`_ is used as a wrapper.

To run the test suite with the linters, you simply need to run: ::

    tox -e lint

To build the docs: ::

    tox -e docs

.. _dev-environment:

Creating a dedicated environment
================================

Alternatively, you should set up a dedicated environment to decouple your FastF1
development from other Python and FastF1 installations on your system.
Here we use python's virtual environment `venv`_, but you may also use others
such as conda.

.. _venv: https://docs.python.org/3/library/venv.html

A new environment can be set up with ::

   python -m venv <file folder location>

and activated with one of the following::

   source <file folder location>/bin/activate  # Linux/macOS
   <file folder location>\Scripts\activate.bat  # Windows cmd.exe
   <file folder location>\Scripts\Activate.ps1  # Windows PowerShell

Whenever you plan to work on FastF1, remember to activate the development
environment in your shell.

Retrieving the latest version of the code
=========================================

FastF1 is hosted at https://github.com/theOehrly/Fast-F1.git.

    git clone https://github.com/theOehrly/Fast-F1.git

This will place the sources in a directory :file:`Fast-F1` below your
current working directory.

If you have the proper privileges, you can use ``git@`` instead of
``https://``, which works through the ssh protocol and might be easier to use
if you are using 2-factor authentication.

The data that the tests and the documentation build run against is provided by
two git submodules. Fetch them from within the :file:`Fast-F1` directory, as
needed, using ::

    git submodule update --init --depth 1 fastf1/testing/data   # for the tests
    git submodule update --init --depth 1 docs/data             # for the docs

Each of these downloads roughly 80 MB and uses a few hundred MB of disk space.
See :ref:`testing_test_data` and :ref:`documenting_doc_data` for details.

Installing FastF1 in editable mode
======================================
Install FastF1 in editable mode from the :file:`Fast-F1` directory
using the command ::

    python -m pip install -e .

The 'editable/develop mode', builds everything and places links in your Python
environment so that Python will be able to import FastF1 from your
development source directory. This allows you to import your modified version
of FastF1 without re-installing after every change.

.. _install_pre_commit:

Installing additional dependencies for development
==================================================
To install additional dependencies for development and testing run the
following command within the :file:`Fast-F1` directory::

    python -m pip install -r requirements/dev.txt

If you also want to build the documentation, you need to install further
additional dependencies::

    python -m pip install -r requirements/doc-build.txt


.. _pre_commit_hooks:

Installing pre-commit hooks
===========================
It is recommended to install `pre-commit <https://pre-commit.com/>`_ hooks.
These will automatically check and partially fix code style issues (using the
ruff linter and isort) when you run ``git commit``. The hooks are defined in
the top level ``.pre-commit-config.yaml`` file. To install the hooks ::

    pip install pre-commit
    pre-commit install
