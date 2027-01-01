import { Injectable, OnDestroy, effect, inject, signal } from '@angular/core';
import {
  Unsubscribe,
  collection,
  deleteDoc,
  doc,
  getDocs,
  limit,
  onSnapshot,
  orderBy,
  query,
  setDoc,
  writeBatch,
} from 'firebase/firestore';
import {
  DEFAULT_DOORBELL_CONFIG,
  DoorbellConfig,
  DoorbellMeta,
  NodeRole,
  NodeStatus,
  RemoteAction,
  RingEvent,
  generateDeviceToken,
  normalizeEmail,
} from '../models/doorbell.models';
import { AuthService } from './auth.service';
import { FirebaseService, OperationType } from './firebase.service';

@Injectable({ providedIn: 'root' })
export class DoorbellService implements OnDestroy {
  private readonly firebase = inject(FirebaseService);
  private readonly auth = inject(AuthService);

  private metaUnsub: Unsubscribe | null = null;
  private configUnsub: Unsubscribe | null = null;
  private strikerStatusUnsub: Unsubscribe | null = null;
  private sensorStatusUnsub: Unsubscribe | null = null;
  private eventsUnsub: Unsubscribe | null = null;

  readonly meta = signal<DoorbellMeta | null>(null);
  readonly config = signal<DoorbellConfig>({ ...DEFAULT_DOORBELL_CONFIG });
  readonly strikerStatus = signal<NodeStatus | null>(null);
  readonly sensorStatus = signal<NodeStatus | null>(null);
  readonly ringEvents = signal<RingEvent[]>([]);

  readonly loading = signal(false);
  readonly saving = signal(false);
  readonly commandPending = signal<string | null>(null);
  readonly notice = signal<string | null>(null);
  readonly error = signal<string | null>(null);

  constructor() {
    effect(() => {
      if (this.auth.isAdmin()) {
        this.bindAdminSubscriptions();
      } else {
        this.unbindAll();
      }
    });
  }

  ngOnDestroy(): void {
    this.unbindAll();
  }

  private unbindAll(): void {
    this.metaUnsub?.();
    this.configUnsub?.();
    this.strikerStatusUnsub?.();
    this.sensorStatusUnsub?.();
    this.eventsUnsub?.();
    this.metaUnsub = null;
    this.configUnsub = null;
    this.strikerStatusUnsub = null;
    this.sensorStatusUnsub = null;
    this.eventsUnsub = null;
    this.meta.set(null);
    this.strikerStatus.set(null);
    this.sensorStatus.set(null);
    this.ringEvents.set([]);
  }

  private bindAdminSubscriptions(): void {
    this.unbindAll();
    this.loading.set(true);
    this.error.set(null);

    const db = this.firebase.firestore;
    const metaRef = doc(db, 'appConfig', 'doorbellMeta');
    this.metaUnsub = onSnapshot(
      metaRef,
      async (snap) => {
        this.loading.set(false);
        if (!snap.exists()) {
          await this.initializeSingletonMeta();
          return;
        }
        const data = snap.data() as DoorbellMeta;
        this.meta.set(data);
        this.bindNodeDocs(data);
      },
      (err) => {
        this.loading.set(false);
        this.error.set(err.message);
        this.firebase.handleFirestoreError(err, OperationType.GET, 'appConfig/doorbellMeta');
      }
    );

    const eventsQuery = query(
      collection(db, 'ringEvents'),
      orderBy('timestamp', 'desc'),
      limit(30)
    );
    this.eventsUnsub = onSnapshot(
      eventsQuery,
      (snap) => {
        const rows: RingEvent[] = snap.docs.map((d) => {
          const v = d.data();
          return {
            id: d.id,
            deviceToken: String(v['deviceToken'] ?? ''),
            role: String(v['role'] ?? 'striker'),
            source: String(v['source'] ?? 'doorbell'),
            acked: Boolean(v['acked'] ?? true),
            attempts: Number(v['attempts'] ?? 1),
            latencyMs: Number(v['latencyMs'] ?? 0),
            suppressedReason: String(v['suppressedReason'] ?? ''),
            timestamp: Number(v['timestamp'] ?? 0),
          };
        });
        this.ringEvents.set(rows);
      },
      (err) => {
        this.error.set(err.message);
      }
    );
  }

  private bindNodeDocs(meta: DoorbellMeta): void {
    this.configUnsub?.();
    this.strikerStatusUnsub?.();
    this.sensorStatusUnsub?.();

    const db = this.firebase.firestore;

    if (meta.strikerToken) {
      this.configUnsub = onSnapshot(
        doc(db, 'doorbellConfig', meta.strikerToken),
        (snap) => {
          if (snap.exists()) {
            this.config.set({
              ...DEFAULT_DOORBELL_CONFIG,
              ...(snap.data() as Partial<DoorbellConfig>),
            });
          }
        },
        (err) => this.error.set(err.message)
      );

      this.strikerStatusUnsub = onSnapshot(
        doc(db, 'doorbellStatus', meta.strikerToken),
        (snap) => {
          this.strikerStatus.set(snap.exists() ? (snap.data() as NodeStatus) : null);
        },
        (err) => this.error.set(err.message)
      );
    }

    if (meta.sensorToken) {
      this.sensorStatusUnsub = onSnapshot(
        doc(db, 'doorbellStatus', meta.sensorToken),
        (snap) => {
          this.sensorStatus.set(snap.exists() ? (snap.data() as NodeStatus) : null);
        },
        (err) => this.error.set(err.message)
      );
    }
  }

  private async initializeSingletonMeta(): Promise<void> {
    const email = normalizeEmail(this.auth.user()?.email) || 'admin';
    const now = Date.now();
    const initial: DoorbellMeta = {
      strikerToken: generateDeviceToken(32),
      sensorToken: generateDeviceToken(32),
      updatedAt: now,
      updatedBy: email,
    };
    const db = this.firebase.firestore;
    try {
      const batch = writeBatch(db);
      batch.set(doc(db, 'appConfig', 'doorbellMeta'), initial);
      const baseCfg: DoorbellConfig = {
        ...DEFAULT_DOORBELL_CONFIG,
        updatedAt: now,
        updatedBy: email,
      };
      batch.set(doc(db, 'doorbellConfig', initial.strikerToken), baseCfg);
      batch.set(doc(db, 'doorbellConfig', initial.sensorToken), baseCfg);
      await batch.commit();
      this.notice.set('Initialized singleton Sensor & Striker device tokens.');
    } catch (err) {
      this.error.set(err instanceof Error ? err.message : 'Failed initializing doorbell metadata');
    }
  }

  async saveConfig(nextCfg: DoorbellConfig): Promise<boolean> {
    const meta = this.meta();
    if (!meta) return false;
    this.saving.set(true);
    this.error.set(null);
    this.notice.set(null);

    const email = normalizeEmail(this.auth.user()?.email) || 'admin';
    const payload: DoorbellConfig = {
      ...nextCfg,
      updatedAt: Date.now(),
      updatedBy: email,
    };

    try {
      const db = this.firebase.firestore;
      const batch = writeBatch(db);
      batch.set(doc(db, 'doorbellConfig', meta.strikerToken), payload);
      batch.set(doc(db, 'doorbellConfig', meta.sensorToken), payload);
      await batch.commit();
      this.config.set(payload);
      this.notice.set('Configuration saved — both Pico nodes will apply within ~15 s.');
      return true;
    } catch (err) {
      this.error.set(err instanceof Error ? err.message : 'Failed saving configuration');
      return false;
    } finally {
      this.saving.set(false);
    }
  }

  async sendCommand(role: NodeRole, action: RemoteAction): Promise<void> {
    const meta = this.meta();
    if (!meta) return;
    const token = role === 'striker' ? meta.strikerToken : meta.sensorToken;
    if (!token) return;

    const key = `${role}:${action}`;
    this.commandPending.set(key);
    this.error.set(null);
    this.notice.set(null);

    const now = Date.now();
    const commandId = Math.floor(now / 1000);
    const email = normalizeEmail(this.auth.user()?.email) || 'admin';

    try {
      await setDoc(doc(this.firebase.firestore, 'doorbellCommands', token), {
        commandId,
        action,
        requestedAt: now,
        requestedBy: email,
      });
      const label =
        action === 'test_ring'
          ? 'Test Ring'
          : action === 'start_portal'
            ? 'Wi-Fi Setup Portal'
            : 'Reboot';
      this.notice.set(`Queued "${label}" for ${role} node (executes within ~5 s).`);
    } catch (err) {
      this.error.set(err instanceof Error ? err.message : 'Failed sending command');
    } finally {
      this.commandPending.set(null);
    }
  }

  async regenerateToken(role: NodeRole): Promise<void> {
    const meta = this.meta();
    if (!meta) return;
    const email = normalizeEmail(this.auth.user()?.email) || 'admin';
    const now = Date.now();
    const nextToken = generateDeviceToken(32);
    const nextMeta: DoorbellMeta = {
      ...meta,
      strikerToken: role === 'striker' ? nextToken : meta.strikerToken,
      sensorToken: role === 'sensor' ? nextToken : meta.sensorToken,
      updatedAt: now,
      updatedBy: email,
    };

    try {
      const db = this.firebase.firestore;
      const batch = writeBatch(db);
      batch.set(doc(db, 'appConfig', 'doorbellMeta'), nextMeta);
      batch.set(doc(db, 'doorbellConfig', nextToken), {
        ...this.config(),
        updatedAt: now,
        updatedBy: email,
      });
      await batch.commit();
      this.notice.set(
        `Rotated ${role} device token — update wifi.json on the ${role} Pico.`
      );
    } catch (err) {
      this.error.set(err instanceof Error ? err.message : 'Failed rotating token');
    }
  }

  async clearRingHistory(): Promise<void> {
    this.error.set(null);
    try {
      const snap = await getDocs(collection(this.firebase.firestore, 'ringEvents'));
      const deletes = snap.docs.map((d) => deleteDoc(d.ref));
      await Promise.all(deletes);
      this.notice.set('Ring history cleared.');
    } catch (err) {
      this.error.set(err instanceof Error ? err.message : 'Failed clearing ring history');
    }
  }

  buildWifiJson(role: NodeRole): string {
    const meta = this.meta();
    const token = role === 'striker' ? meta?.strikerToken ?? '' : meta?.sensorToken ?? '';
    return JSON.stringify(
      {
        networks: [{ ssid: 'YOUR_WIFI_SSID', password: 'YOUR_WIFI_PASSWORD' }],
        firebase_project_id: this.firebase.projectId,
        firestore_database_id: this.firebase.databaseId,
        device_token: token,
        config_poll_interval_ms: this.config().configPollIntervalMs,
        command_poll_interval_ms: 5000,
        ota_poll_interval_ms: 30000,
        heartbeat_interval_ms: this.config().heartbeatIntervalMs,
      },
      null,
      2
    );
  }

  buildSettingsJson(role: NodeRole): string {
    return JSON.stringify(
      {
        role,
        ap_ssid: role === 'striker' ? 'PicoDoorbell-Striker-Setup' : 'PicoDoorbell-Sensor-Setup',
        setup_btn_pin: null,
        rgb_led_pin: null,
        rgb_led_order: 'RGB',
        rgb_led_brightness: 0.25,
      },
      null,
      2
    );
  }
}
