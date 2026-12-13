from __future__ import annotations
import json
from dataclasses import dataclass, field
from pathlib import Path

@dataclass
class Settings:
    roots: list[str] = field(default_factory=list)
    workspace: str = "./mcr_workspace"
    seed_file: str | None = None
    max_file_mb: int = 512
    max_series: int = 96
    max_pairs: int = 150
    max_triples: int = 80
    max_points_per_series: int = 20000
    max_findings: int = 400
    motif_windows: list[int] = field(default_factory=lambda: [4, 6, 9, 12])
    max_motif_anchors: int = 45
    max_motif_pairs: int = 10
    min_series_points: int = 14
    max_lag: int = 4
    max_period: int = 32
    seed_similarity_threshold: float = 0.82
    random_seed: int = 104729
    device: str = "auto"
    json_max_mb: int = 128
    limit_seconds: int = 0

    @classmethod
    def load(cls, p: str | Path) -> 'Settings':
        p = Path(p).expanduser().resolve()
        d = json.loads(p.read_text(encoding='utf-8'))
        if not isinstance(d, dict): raise ValueError('config precisa ser objeto JSON')
        permitted = set(cls.__dataclass_fields__)
        unknown = set(d) - permitted
        if unknown: raise ValueError(f'config com campos desconhecidos: {sorted(unknown)}')
        base = p.parent
        d['roots'] = [str((base/Path(x).expanduser()).resolve()) for x in d.get('roots', [])]
        if 'workspace' in d: d['workspace'] = str((base/Path(d['workspace']).expanduser()).resolve())
        if d.get('seed_file'): d['seed_file'] = str((base/Path(d['seed_file']).expanduser()).resolve())
        cfg = cls(**d)
        if not cfg.roots: raise ValueError('informe pelo menos uma pasta em roots')
        if cfg.device not in {'cpu','cuda','auto'}: raise ValueError('device deve ser cpu, cuda ou auto')
        if cfg.max_series < 1 or cfg.max_findings < 1: raise ValueError('limites devem ser positivos')
        return cfg

    def ensure(self):
        for root in self.roots:
            if not Path(root).is_dir(): raise FileNotFoundError(f'Pasta inexistente: {root}')
        wp = Path(self.workspace)
        wp.mkdir(parents=True, exist_ok=True)
        for root in self.roots:
            if wp.resolve() == Path(root).resolve(): raise ValueError('workspace nao pode ser a propria pasta-fonte')
