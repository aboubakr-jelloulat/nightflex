# Offline password screening

`common-passwords.txt.gz` is copied unchanged from Django 5.2:
https://github.com/django/django/blob/5.2/django/contrib/auth/common-passwords.txt.gz

SHA-256: `3c1baed62596de36860824eb3f436d5932d37ca8b06e59df78f5a44ec175afe4`
The file contains 19,640 entries. Redistribution terms are in `LICENSE.django`.
No Django runtime dependency or password-screening network request is added.

On security maintenance releases, compare the list with the selected upstream
Django release, review its license, replace the file, update the version/checksum,
and run the password policy tests. Keep this data and license in the image.

The backend compares the complete, stripped, case-folded candidate against this
list and a small explicit set of Nightflex-specific passwords. The original
password is returned unchanged for hashing. This is a bounded local common-password
screen, not exhaustive breached-password detection. The minimum length is 8 characters; candidates that meet this minimum are still
rejected when they match the list or the explicit Nightflex-specific set.
