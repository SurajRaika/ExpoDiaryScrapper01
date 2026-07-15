from detector.hash_detector import generate_hash

def test_generate_hash_md5():
    text = "Hello World"
    # MD5 hash for "Hello World" is "b10a8db164e0754105b7a99be72e3fe5"
    expected = "b10a8db164e0754105b7a99be72e3fe5"
    assert generate_hash(text) == expected

def test_generate_hash_empty():
    text = ""
    # MD5 for empty string
    expected = "d41d8cd98f00b204e9800998ecf8427e"
    assert generate_hash(text) == expected
