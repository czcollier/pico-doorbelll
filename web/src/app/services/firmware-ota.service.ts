import { Injectable, OnDestroy, effect, inject, signal } from '@angular/core';
import { Unsubscribe, doc, onSnapshot, setDoc } from 'firebase/firestore';
import { FirmwareBundleMeta, FirmwareFileMeta, NodeRole } from '../models/doorbell.models';
import { AuthService } from './auth.service';
import { DoorbellService } from './doorbell.service';
import { FirebaseService } from './firebase.service';

export interface StagedFirmwareFile {
  filename: string;
  code: string;
  sha256: string;
  sizeBytes: number;
}

const ALLOWED_OTA_FILES = new Set([
  'main.py',
  'striker_node.py',
  'sensor_node.py',
  'cloud_sync.py',
  'ota_multi.py',
]);

async function computeSha256Hex(text: string): Promise<string> {
  const data = new TextEncoder().encode(text);
  const hashBuf = await crypto.subtle.digest('SHA-256', data);
  return Array.from(new Uint8Array(hashBuf), (v) => v.toString(16).padStart(2, '0')).join('');
}

function parseBundleDoc(data: Record<string, unknown>): FirmwareBundleMeta {
  const files: FirmwareFileMeta[] = [];
  let totalBytes = 0;

  const rawFiles = data['files'] as Record<string, { code?: string; sha256?: string }> | undefined;
  if (rawFiles && typeof rawFiles === 'object') {
    for (const filename of Object.keys(rawFiles).sort()) {
      const entry = rawFiles[filename];
      const code = String(entry?.code ?? '');
      const sizeBytes = new TextEncoder().encode(code).length;
      totalBytes += sizeBytes;
      files.push({
        filename,
        sha256: String(entry?.sha256 ?? ''),
        sizeBytes,
      });
    }
  } else if (typeof data['code'] === 'string') {
    const code = data['code'];
    const sizeBytes = new TextEncoder().encode(code).length;
    totalBytes = sizeBytes;
    files.push({
      filename: String(data['filename'] ?? 'main.py'),
      sha256: String(data['sha256'] ?? ''),
      sizeBytes,
    });
  }

  return {
    version: Number(data['version'] ?? 0),
    bundleSha256: String(data['bundleSha256'] ?? data['sha256'] ?? ''),
    files,
    totalBytes,
    updatedAt: Number(data['updatedAt'] ?? 0),
  };
}

@Injectable({ providedIn: 'root' })
export class FirmwareOtaService implements OnDestroy {
  private readonly firebase = inject(FirebaseService);
  private readonly auth = inject(AuthService);
  private readonly doorbell = inject(DoorbellService);

  private strikerUnsub: Unsubscribe | null = null;
  private sensorUnsub: Unsubscribe | null = null;

  readonly strikerCurrent = signal<FirmwareBundleMeta | null>(null);
  readonly sensorCurrent = signal<FirmwareBundleMeta | null>(null);
  readonly uploading = signal(false);
  readonly statusMessage = signal('');
  readonly errorMessage = signal('');

  constructor() {
    effect(() => {
      const meta = this.doorbell.meta();
      if (!this.auth.isAdmin() || !meta) {
        this.unbind();
        return;
      }
      this.bind(meta.strikerToken, meta.sensorToken);
    });
  }

  ngOnDestroy(): void {
    this.unbind();
  }

  private unbind(): void {
    this.strikerUnsub?.();
    this.sensorUnsub?.();
    this.strikerUnsub = null;
    this.sensorUnsub = null;
    this.strikerCurrent.set(null);
    this.sensorCurrent.set(null);
  }

  private bind(strikerToken: string, sensorToken: string): void {
    this.unbind();
    const db = this.firebase.firestore;

    if (strikerToken) {
      this.strikerUnsub = onSnapshot(
        doc(db, 'deviceFirmware', strikerToken),
        (snap) => {
          this.strikerCurrent.set(
            snap.exists() ? parseBundleDoc(snap.data() as Record<string, unknown>) : null
          );
        },
        (err) => this.errorMessage.set(err.message)
      );
    }

    if (sensorToken) {
      this.sensorUnsub = onSnapshot(
        doc(db, 'deviceFirmware', sensorToken),
        (snap) => {
          this.sensorCurrent.set(
            snap.exists() ? parseBundleDoc(snap.data() as Record<string, unknown>) : null
          );
        },
        (err) => this.errorMessage.set(err.message)
      );
    }
  }

  async stageFiles(fileList: FileList | File[]): Promise<StagedFirmwareFile[]> {
    this.errorMessage.set('');
    const staged: StagedFirmwareFile[] = [];
    const seen = new Set<string>();

    for (const file of Array.from(fileList)) {
      const name = file.name.trim();
      if (!ALLOWED_OTA_FILES.has(name)) {
        throw new Error(
          `Unsupported filename "${name}". Allowed OTA modules: main.py, striker_node.py, sensor_node.py, cloud_sync.py, ota_multi.py.`
        );
      }
      if (seen.has(name)) continue;
      seen.add(name);

      const code = await file.text();
      if (!code.trim()) {
        throw new Error(`File "${name}" is empty.`);
      }
      const sizeBytes = new TextEncoder().encode(code).length;
      if (sizeBytes > 131072) {
        throw new Error(`File "${name}" exceeds 128 KB per-file limit.`);
      }
      const sha256 = await computeSha256Hex(code);
      staged.push({ filename: name, code, sha256, sizeBytes });
    }

    const total = staged.reduce((acc, f) => acc + f.sizeBytes, 0);
    if (total > 262144) {
      throw new Error('Total firmware bundle exceeds 256 KB limit.');
    }
    return staged.sort((a, b) => a.filename.localeCompare(b.filename));
  }

  async uploadBundle(target: NodeRole | 'both', files: StagedFirmwareFile[]): Promise<void> {
    const uid = this.auth.user()?.uid;
    const meta = this.doorbell.meta();
    if (!uid || !meta || files.length === 0) return;

    this.uploading.set(true);
    this.errorMessage.set('');
    this.statusMessage.set('');

    try {
      const sorted = [...files].sort((a, b) => a.filename.localeCompare(b.filename));
      const manifestText = sorted.map((f) => `${f.filename}:${f.sha256}`).join('\n');
      const bundleSha256 = await computeSha256Hex(manifestText);
      const filesMap: Record<string, { code: string; sha256: string }> = {};
      for (const f of sorted) {
        filesMap[f.filename] = { code: f.code, sha256: f.sha256 };
      }

      const targets: { role: NodeRole; token: string; currentVer: number }[] = [];
      if (target === 'striker' || target === 'both') {
        targets.push({
          role: 'striker',
          token: meta.strikerToken,
          currentVer: this.strikerCurrent()?.version ?? 0,
        });
      }
      if (target === 'sensor' || target === 'both') {
        targets.push({
          role: 'sensor',
          token: meta.sensorToken,
          currentVer: this.sensorCurrent()?.version ?? 0,
        });
      }

      const now = Date.now();
      const db = this.firebase.firestore;
      const summary: string[] = [];

      for (const t of targets) {
        const nextVersion = t.currentVer + 1;
        await setDoc(doc(db, 'deviceFirmware', t.token), {
          ownerUid: uid,
          version: nextVersion,
          bundleSha256,
          files: filesMap,
          updatedAt: now,
        });
        summary.push(`${t.role} v${nextVersion}`);
      }

      this.statusMessage.set(
        `Uploaded ${sorted.length} file(s) (${bundleSha256.slice(0, 8)}…) to ${summary.join(' & ')} — Pico will verify, stage & reboot within ~30 s.`
      );
    } catch (err) {
      this.errorMessage.set(err instanceof Error ? err.message : 'Multi-file OTA upload failed');
    } finally {
      this.uploading.set(false);
    }
  }
}
