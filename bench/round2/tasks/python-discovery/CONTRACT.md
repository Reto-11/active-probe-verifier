# Contract: python-discovery

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. s1: For a universal2 build, with any macOS version in the platform string, machine is the architecture in the queried interpreter's own platform_machine marker; the asking process's architecture has no influence, and several interpreters in one process each give their own answer.
- S2. s2: The universal2 machine value uses the usual canonical spelling: case-insensitive, with aliases folded (AMD64 to x86_64, aarch64 to arm64).
- S3. s3: The spec string and satisfies agree with that machine: a spec asking for that architecture is accepted and one asking for another is rejected.
- S4. s4: The rule holds both for interpreters freshly queried with from_exe and for information restored through from_dict or from_json.
- S5. s5: Builds that are not universal2 keep deriving machine from their own platform string even if platform_machine differs; win32 stays x86 and a missing platform string stays unknown.
- S6. s6: The recorded sysconfig_platform and marker_environment still show exactly what the interpreter reported.

Left open (no label may depend on these):
- O1. What machine should be for a universal2 build whose platform_machine marker is missing or empty.
- O2. Whether on-disk or in-memory cached interpreter information must be refreshed when the same universal2 interpreter is later run under a different architecture.
- O3. How other multi-architecture macOS platform tags, such as intel, fat or universal, should be reported.
- O4. Whether discovery should launch a universal2 interpreter under a different architecture in order to satisfy a requested machine.
