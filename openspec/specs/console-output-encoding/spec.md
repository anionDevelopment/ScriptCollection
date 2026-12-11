# Console Output Encoding Specification

## Purpose

Records which encoding the processes of this product use for their standard-streams, which code has to take care of that and how this is verified.

Python encodes the output which is written to a pipe or a file with the encoding of the system-locale, on Windows for example `cp1252`.
Such an encoding does not know many characters, so writing the output of a started program (for example the `✓` of a test-runner), a file-name or the content of a file ends the process with a `UnicodeEncodeError`.
It does not happen when the output is written to a console, and usually not on Linux, so it is easily missed while developing.

Two mechanisms are required, because each of them covers a case which the other one does not:

- `GeneralUtilities.reconfigure_standard_input_and_outputs()` switches the streams of the running process to UTF-8. It is needed for a process which was not started by this product, for example one which is started by a user, by `task` or by a build-pipeline.
- The environment-variable `PYTHONIOENCODING` tells a started python-program and its child-processes to use UTF-8. It also covers programs which never call the function above.

An entry point is a function with which a process of this product begins: the function behind a command which is registered in the section `project.scripts` of `pyproject.toml`, and every function of a `TFCPS`-class with the suffix `_CLI` which parses the command-line of a script.

## Requirements

### Requirement: Every entry point switches its standard-streams to UTF-8

Every entry point SHALL call `GeneralUtilities.reconfigure_standard_input_and_outputs()` before it writes any output and before it reads from standard-input.

An entry point SHALL only omit the call if every text it can write, including error-messages, consists of ASCII-characters which are part of the source-code.
Such an exception SHALL be listed by name, together with its reason, in the testcase which verifies this requirement.

#### Scenario: The output of an entry point is written to a pipe

- **WHEN** an entry point is executed while the encoding of the system-locale is `cp1252`, its output is written to a pipe and it writes the character `✓`
- **THEN** the character is written encoded as UTF-8 and the process does not fail

#### Scenario: A new entry point is added

- **WHEN** a new command or a new `_CLI`-class is added
- **THEN** its entry point calls the function, or it is listed as an exception with its reason

### Requirement: Code which is not an entry point does not change the standard-streams

A function which is not an entry point SHALL NOT call `GeneralUtilities.reconfigure_standard_input_and_outputs()`.
The streams belong to the process, and a function which is used as a library, for example one which starts a program, must not change them as a side effect.

#### Scenario: The library is used by another program

- **WHEN** another program imports this product and calls a function which is not an entry point
- **THEN** the encoding of the standard-streams of that program stays unchanged

### Requirement: Started programs get the encoding through their environment

Every program-runner which starts a program on the local machine and reads its output SHALL set the environment-variable `PYTHONIOENCODING` to `utf-8` for the started program.
A value which the caller gives explicitly SHALL take precedence.
The runner SHALL NOT set `PYTHONUTF8`, because that would also change the encoding of the files which the started program reads and writes.

#### Scenario: A python-program is started

- **WHEN** a python-program which does not switch its streams itself is started by this product and writes the character `✓`
- **THEN** it does not fail and its output is read correctly

#### Scenario: The caller chooses another encoding

- **WHEN** the caller passes `PYTHONIOENCODING` in the environment-variables of the call
- **THEN** the started program gets the value of the caller

### Requirement: Testcases verify the entry points without a list which has to be maintained

The testcases SHALL determine the entry points from the source of truth, which is `pyproject.toml` for the commands and the `_CLI`-classes of `TFCPS`, so that an entry point which is added later is verified without changing the testcase.
The only list which is maintained by hand SHALL be the list of the exceptions.

#### Scenario: A new entry point without the call

- **WHEN** an entry point is added which neither calls the function nor is listed as an exception
- **THEN** a testcase fails and names this entry point
