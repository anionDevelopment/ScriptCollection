import re
import struct
import hashlib
from ...GeneralUtilities import GeneralUtilities


class TFCPS_AndroidApkSignature:
    """Reads which certificate an apk is signed with, without the android-sdk (so it also works in SCBuilder, which does not
    contain the android-sdk).

    The certificate is the identity of an app: android installs an update only if it is signed with the same certificate as
    the installed app, and a store which publishes the apk signed by its developer (for example F-Droid with a reproducible
    build, see the article "RemoteBuild" in the reference) accepts only apks signed with the certificate it knows. Such a
    store states that certificate by the SHA-256-fingerprint of the certificate (F-Droid in "AllowedAPKSigningKeys" of the
    metadata of the app), in lowercase hexadecimal digits without separators. This class uses exactly that format, so the
    fingerprint of the metadata of the store can be compared directly.

    Only the signature-schemes v2 and v3 (the "APK Signing Block", see
    https://source.android.com/docs/security/features/apksigning/v2) are read. An apk which is signed only with the
    jar-signature-scheme v1 is not supported: every apk built by a current android-gradle-plugin is signed with v2 or v3 as
    well."""

    # The magic which ends the "APK Signing Block", which is located directly in front of the central directory of the apk.
    __signing_block_magic: bytes = b"APK Sig Block 42"
    # The ids of the entries of the "APK Signing Block" which contain the signers of the signature-schemes v2, v3 and v3.1.
    __signature_scheme_block_ids: list[int] = [0x7109871a, 0xf05368c0, 0x1b93ad61]
    # The signature of the "end of central directory record" of a zip-file.
    __end_of_central_directory_signature: bytes = b"PK\x05\x06"
    # The size of the "end of central directory record" without its comment.
    __end_of_central_directory_size: int = 22
    # The maximal length of the comment of a zip-file, which is located behind the "end of central directory record".
    __maximal_zip_comment_length: int = 65535
    # A SHA-256-fingerprint in the format of the metadata of F-Droid.
    __fingerprint_pattern = re.compile(r"^[0-9a-f]{64}$")

    @staticmethod
    @GeneralUtilities.check_arguments
    def get_sha256_fingerprints_of_signing_certificates(apk_file: str) -> list[str]:
        """Returns the SHA-256-fingerprints (lowercase hexadecimal digits without separators) of the certificates the given
        apk is signed with, sorted and without duplicates. An apk which is signed with the same certificate by several
        signature-schemes (for example v2 and v3) therefore results in one fingerprint."""
        with open(apk_file, "rb") as file:
            content = file.read()
        result: set[str] = set()
        for signature_scheme_block in TFCPS_AndroidApkSignature.__get_signature_scheme_blocks(content, apk_file):
            for signer in TFCPS_AndroidApkSignature.__read_length_prefixed_sequence(TFCPS_AndroidApkSignature.__read_length_prefixed_value(signature_scheme_block, 0, apk_file)[0], apk_file):
                signed_data = TFCPS_AndroidApkSignature.__read_length_prefixed_value(signer, 0, apk_file)[0]
                # The signed data starts with the digests, followed by the certificates. The first certificate is the one of
                # the signer itself; further ones would only be the chain which issued it.
                certificates_offset = TFCPS_AndroidApkSignature.__read_length_prefixed_value(signed_data, 0, apk_file)[1]
                certificates = TFCPS_AndroidApkSignature.__read_length_prefixed_sequence(TFCPS_AndroidApkSignature.__read_length_prefixed_value(signed_data, certificates_offset, apk_file)[0], apk_file)
                GeneralUtilities.assert_condition(len(certificates) > 0, f'A signer of the apk "{apk_file}" does not contain a certificate.')
                result.add(hashlib.sha256(certificates[0]).hexdigest())
        return sorted(result)

    @staticmethod
    @GeneralUtilities.check_arguments
    def assert_is_signed_with_certificate(apk_file: str, expected_sha256_fingerprint: str) -> None:
        """Verifies that the given apk is signed with exactly the certificate whose SHA-256-fingerprint is given (lowercase
        hexadecimal digits without separators, the format of "AllowedAPKSigningKeys" of F-Droid) and with no other one."""
        GeneralUtilities.assert_condition(TFCPS_AndroidApkSignature.__fingerprint_pattern.fullmatch(expected_sha256_fingerprint) is not None, f'"{expected_sha256_fingerprint}" is not a SHA-256-fingerprint in the expected format (64 lowercase hexadecimal digits without separators, like "AllowedAPKSigningKeys" of F-Droid).')
        actual_fingerprints = TFCPS_AndroidApkSignature.get_sha256_fingerprints_of_signing_certificates(apk_file)
        GeneralUtilities.assert_condition(actual_fingerprints == [expected_sha256_fingerprint], f'The apk "{apk_file}" is expected to be signed only with the certificate "{expected_sha256_fingerprint}", but it is signed with {", ".join(actual_fingerprints)}.')

    @staticmethod
    @GeneralUtilities.check_arguments
    def __get_signature_scheme_blocks(content: bytes, apk_file: str) -> list[bytes]:
        """Returns the values of the entries of the "APK Signing Block" of the given apk which belong to the
        signature-schemes v2, v3 and v3.1."""
        central_directory_offset = TFCPS_AndroidApkSignature.__get_central_directory_offset(content, apk_file)
        magic_offset = central_directory_offset-len(TFCPS_AndroidApkSignature.__signing_block_magic)
        GeneralUtilities.assert_condition(magic_offset >= 8 and content[magic_offset:central_directory_offset] == TFCPS_AndroidApkSignature.__signing_block_magic, f'The apk "{apk_file}" does not contain an "APK Signing Block", so it is not signed with the signature-scheme v2 or v3.')
        # The block is "size (8 bytes), entries, size (8 bytes), magic (16 bytes)"; the size does not count the first size-field.
        block_size = struct.unpack_from("<Q", content, magic_offset-8)[0]
        block_start = central_directory_offset-block_size-8
        GeneralUtilities.assert_condition(block_start >= 0 and struct.unpack_from("<Q", content, block_start)[0] == block_size, f'The "APK Signing Block" of the apk "{apk_file}" is malformed.')
        result: list[bytes] = []
        position = block_start+8
        entries_end = magic_offset-8
        while position < entries_end:
            GeneralUtilities.assert_condition(position+12 <= entries_end, f'The "APK Signing Block" of the apk "{apk_file}" is malformed.')
            # Every entry is "length (8 bytes, counts id and value), id (4 bytes), value".
            entry_length, entry_id = struct.unpack_from("<QI", content, position)
            entry_end = position+8+entry_length
            GeneralUtilities.assert_condition(entry_length >= 4 and entry_end <= entries_end, f'The "APK Signing Block" of the apk "{apk_file}" is malformed.')
            if entry_id in TFCPS_AndroidApkSignature.__signature_scheme_block_ids:
                result.append(content[position+12:entry_end])
            position = entry_end
        GeneralUtilities.assert_condition(len(result) > 0, f'The apk "{apk_file}" is not signed with the signature-scheme v2 or v3.')
        return result

    @staticmethod
    @GeneralUtilities.check_arguments
    def __get_central_directory_offset(content: bytes, apk_file: str) -> int:
        """Returns the offset of the central directory of the given zip-file, which is stated in its "end of central
        directory record"."""
        search_start = max(0, len(content)-TFCPS_AndroidApkSignature.__end_of_central_directory_size-TFCPS_AndroidApkSignature.__maximal_zip_comment_length)
        end_of_central_directory_offset = content.rfind(TFCPS_AndroidApkSignature.__end_of_central_directory_signature, search_start)
        GeneralUtilities.assert_condition(end_of_central_directory_offset >= 0 and end_of_central_directory_offset+TFCPS_AndroidApkSignature.__end_of_central_directory_size <= len(content), f'"{apk_file}" is not a zip-file.')
        return struct.unpack_from("<I", content, end_of_central_directory_offset+16)[0]

    @staticmethod
    @GeneralUtilities.check_arguments
    def __read_length_prefixed_value(data: bytes, offset: int, apk_file: str) -> tuple[bytes, int]:
        """Returns the value which starts at 'offset' in 'data' and is prefixed by its length (4 bytes), together with the
        offset behind it."""
        GeneralUtilities.assert_condition(offset+4 <= len(data), f'The signature of the apk "{apk_file}" is malformed.')
        length = struct.unpack_from("<I", data, offset)[0]
        value_end = offset+4+length
        GeneralUtilities.assert_condition(value_end <= len(data), f'The signature of the apk "{apk_file}" is malformed.')
        return data[offset+4:value_end], value_end

    @staticmethod
    @GeneralUtilities.check_arguments
    def __read_length_prefixed_sequence(data: bytes, apk_file: str) -> list[bytes]:
        """Returns the values of a sequence which consists of length-prefixed values only."""
        result: list[bytes] = []
        offset = 0
        while offset < len(data):
            value, offset = TFCPS_AndroidApkSignature.__read_length_prefixed_value(data, offset, apk_file)
            result.append(value)
        return result
