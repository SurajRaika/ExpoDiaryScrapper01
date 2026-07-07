import hashlib

def generate_hash(text):

    h = hashlib.md5()

    h.update(text.encode())

    return h.hexdigest()