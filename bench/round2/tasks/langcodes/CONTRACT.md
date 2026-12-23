# Contract: langcodes

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. After any number of distinct well-formed tags of any kind are parsed (valid or not, normalize on or off, directly or through helpers such as tag_is_valid and standardize_tag) and the results dropped, at most 5,000 Language objects stay alive.
- S2. The same limit of 5,000 live Language objects holds when the objects are built with Language.make or derived from others with methods such as update, maximize, simplify_script or broaden.
- S3. Parsing tens of thousands of different spellings of the same short tag retains no more than 3 MB.
- S4. Making the same Language.get or Language.make request twice in a row returns the very same object, at any point in the life of the process.
- S5. Results are the same after many thousands of other tags as in a fresh process: normalize=True and normalize=False each give their own answer, and malformed tags still raise LanguageTagError.
- S6. Language objects the caller still holds keep working and keep their values, however many are held and however many other tags are processed.

Left open (no label may depend on these):
- O1. Which entries are forgotten first, and the exact limit below the stated maximum.
- O2. Whether a tag requested again after many others gives the same object as before or a new equivalent one, including how such objects behave as set members or dict keys.
- O3. Memory used when individual tags are extremely long.
- O4. Behaviour and guarantees when several threads parse tags at the same time.
- O5. Whether the limit can be configured by the user.
