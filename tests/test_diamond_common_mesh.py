from collections import Counter
import numpy as np
from src.make_model_process.diamond_common_mesh import common_mesh
from src.make_model_process.diamond_keywordset import blocks, data, nodes_from_text
from tools.preprocess.make_diamond_square import write_partset
from tools.superdyna4.diamond_extractprocess.diamond_common import surface_ids, mesh_ids


def test_common_mesh(tmp_path):
    xy, faces, labels = common_mesh()
    assert Counter(map(len, faces)) == {3: 240, 4: 840}
    for face, (stair, straight) in zip(faces, labels):
        vertices = xy[np.array(face) - 1] - 15
        lower = np.floor(vertices.mean(0))
        assert np.all((vertices >= lower) & (vertices <= lower + 1))
        assert (stair == 1) == (np.abs(lower + 0.5).sum() <= 7.5)
        dist = np.abs(vertices).sum(1)
        if straight == 1:
            assert dist.max() <= np.sqrt(56) + 1e-8
        else:
            assert dist.min() >= np.sqrt(56) - 1e-8
    assert np.count_nonzero(labels[:, 0] != labels[:, 1]) == 60
    decks = []
    for i in (0, 1):
        seed = tmp_path / str(i)
        seed.mkdir()
        path = seed / "keywordset.k"
        write_partset(path, xy, list(zip(labels[:, i], faces)))
        nodes, elements = surface_ids(seed)
        assert nodes == list(range(7148, 8169))
        assert elements == list(range(6481, 7561))
        assert mesh_ids(seed)[2] == list(range(1, 7561))
        text = path.read_text()
        assert [data(v) for k, v in blocks(text) if k == "*CONTROL_SOLID"] == [["1"]]
        xyz = nodes_from_text(text)
        solids = np.array(
            [
                list(map(int, line.split()))
                for k, v in blocks(text)
                if k == "*ELEMENT_SOLID"
                for line in data(v)
            ]
        )
        assert np.array_equal(solids[:, 1], np.tile(labels[:, i], 7))
        decks.append(np.delete(solids, 1, axis=1))
        volumes = []
        for row in solids[:, 2:]:
            wedge = len(set(row)) == 6
            if wedge:
                assert row[4] == row[5] and row[6] == row[7]
            else:
                assert len(set(row)) == 8
            p = np.array([xyz[n] for n in row]) * 1000
            volumes.append(np.linalg.det(p[[1, 3, 4]] - p[0]) / (2 if wedge else 1))
        assert min(volumes) > 0
        assert np.allclose(
            np.bincount(solids[:, 1], weights=volumes), [0, 784, 1379, 1379, 1379, 1379]
        )
    assert np.array_equal(*decks)
