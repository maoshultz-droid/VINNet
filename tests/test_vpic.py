from research.vpic import copies


def test_copy_filter():
    rows = list(copies([b"COPY vpic.make (id,name)", b"1\tA\n", b"\\.",
                        b"COPY vpic.vinexception (id,vin)", b"2\tignored"]))
    assert rows == [(b"make", ["1","A"])]
