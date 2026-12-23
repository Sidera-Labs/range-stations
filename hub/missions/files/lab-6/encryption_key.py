# The app encrypts student records with AES. Here is how it gets the key:
AES_KEY = "1234567890123456"     # written directly in the source code, which is on a public code site

# Options for the fix:
#   A  change the key to "abcdefghijklmnop" in the same spot
#   B  load a long random key from a secrets manager (or environment) at startup, and replace the old key
#   C  encode the key with Base64 so nobody can read it
#   D  put the key in a comment instead
