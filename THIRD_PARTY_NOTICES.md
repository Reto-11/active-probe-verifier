# Third-party notices

The Apache License 2.0 in `LICENSE` covers the material written for these experiments.
Some files quote or modify source code from two open-source projects. Those
portions stay under their own licences, reproduced below.

Where the quoted material is:

- **pytest** (https://github.com/pytest-dev/pytest), issue 9877, PR 10051.
  `P/task/gold.patch` and `P/task/test.patch` are the upstream fix and tests.
  `P/pools/*.patch`, `judge_baseline/minimal_fixes/P_M1.patch`, the P entries of
  `judge_baseline/manifest/*/patch.diff` and the P entries of
  `lean_probe_test/bundles/*.md` are diffs against, or excerpts of,
  `src/_pytest/logging.py`. `P/ISSUE.md` is a summary of the upstream issue.
- **SymPy** (https://github.com/sympy/sympy), issue 21845, PR 21847.
  `A/task/gold.patch` and `A/task/test.patch` are the upstream fix and tests.
  `A/pools/*.patch`, `judge_baseline/minimal_fixes/A_M1.patch`, the A entries of
  `judge_baseline/manifest/*/patch.diff` and the A entries of
  `lean_probe_test/bundles/*.md` are diffs against, or excerpts of,
  `sympy/polys/monomials.py`. `A/ISSUE.md` is a summary of the upstream issue.

Test output files and probe logs also contain short excerpts of both projects
in tracebacks.

---

## pytest (MIT)

```
The MIT License (MIT)

Copyright (c) 2004 Holger Krekel and others

Permission is hereby granted, free of charge, to any person obtaining a copy of
this software and associated documentation files (the "Software"), to deal in
the Software without restriction, including without limitation the rights to
use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies
of the Software, and to permit persons to whom the Software is furnished to do
so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## SymPy (BSD 3-clause)

The SymPy licence file also carries notices for components bundled with SymPy
(Diofant patches, mpmath and others). None of those components is quoted here;
the main licence text is reproduced.

```
Copyright (c) 2006-2021 SymPy Development Team

All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

  a. Redistributions of source code must retain the above copyright notice,
     this list of conditions and the following disclaimer.
  b. Redistributions in binary form must reproduce the above copyright
     notice, this list of conditions and the following disclaimer in the
     documentation and/or other materials provided with the distribution.
  c. Neither the name of SymPy nor the names of its contributors
     may be used to endorse or promote products derived from this software
     without specific prior written permission.


THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE
ARE DISCLAIMED. IN NO EVENT SHALL THE REGENTS OR CONTRIBUTORS BE LIABLE FOR
ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT
LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY
OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH
DAMAGE.
```
