import base64

from anime_picker.providers.normalization import normalize_release


def test_base32_btih_is_canonicalized_to_hex():
    digest = bytes(range(20))
    base32_hash = base64.b32encode(digest).decode("ascii").lower().rstrip("=")
    release = normalize_release("provider-a", {
        "title": "Example S01E01 WEB-DL",
        "size": 100,
        "btih": base32_hash,
    })
    assert release is not None
    assert release.info_hash == digest.hex()
    assert release.magnet.endswith(digest.hex())


def test_magnet_hash_is_used_when_explicit_hash_is_absent():
    digest = bytes(range(20)).hex()
    release = normalize_release("provider-a", {
        "title": "Example S01E01 WEB-DL",
        "size": 100,
        "magnet": f"magnet:?xt=urn:btih:{digest}",
    })
    assert release is not None
    assert release.info_hash == digest


def test_conflicting_magnet_is_not_exposed():
    first = "a" * 40
    second = "b" * 40
    release = normalize_release("provider-a", {
        "title": "Example S01E01 WEB-DL",
        "size": 100,
        "btih": first,
        "magnet": f"magnet:?xt=urn:btih:{second}",
    })
    assert release is not None
    assert release.info_hash == first
    assert release.magnet == ""



def test_file_manifest_normalization_does_not_trust_boolean_or_fractional_numbers():
    release = normalize_release("provider-a", {
        "title": "Example Season 1 BluRay Batch",
        "size": 1000,
        "batch": True,
        "files": [
            {
                "path": "bad.mkv",
                "size": True,
                "season": True,
                "episode": 1.5,
            }
        ],
    })
    assert release is not None
    assert len(release.files) == 1
    assert release.files[0].size_bytes == 0
    assert release.files[0].season_number is None
    assert release.files[0].episode_number is None



def test_release_size_and_seeders_reject_boolean_numeric_values():
    release = normalize_release("provider-a", {
        "title": "Example S01E01 WEB-DL",
        "size": True,
        "seeders": True,
    })
    assert release is not None
    assert release.size_bytes == 0
    assert release.seeders == 0
