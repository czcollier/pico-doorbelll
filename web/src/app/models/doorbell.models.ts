export const ADMIN_ALLOWED_EMAILS: readonly string[] = [
  'czcollier@gmail.com',
  'collierdsc@gmail.com',
];

export type NodeRole = 'striker' | 'sensor';
export type RemoteAction = 'test_ring' | 'reboot' | 'start_portal';

export interface DoorbellMeta {
  strikerToken: string;
  sensorToken: string;
  updatedAt: number;
  updatedBy: string;
}

export interface DoorbellConfig {
  // Striker antique rotary ringer parameters
  pulseOnMs: number;
  strikeDelayMs: number;
  strikeDecMs: number;
  minStrikeDelayMs: number;
  strikesPerBurst: number;
  burstCount: number;
  burstPauseMs: number;
  spinDownStrikes: number;
  spinDownIncMs: number;
  muted: boolean;

  // Quiet hours
  quietHoursEnabled: boolean;
  quietStartHour: number;
  quietStartMinute: number;
  quietEndHour: number;
  quietEndMinute: number;
  utcOffsetMin: number;

  // Sensor & local LAN UDP parameters
  strikerIp: string;
  udpPort: number;
  udpRetries: number;
  udpAckTimeoutMs: number;
  ringResetMs: number;
  startupTestRing: boolean;

  // Cloud polling intervals
  configPollIntervalMs: number;
  heartbeatIntervalMs: number;

  updatedAt?: number;
  updatedBy?: string;
}

export const DEFAULT_DOORBELL_CONFIG: DoorbellConfig = {
  pulseOnMs: 50,
  strikeDelayMs: 50,
  strikeDecMs: 2,
  minStrikeDelayMs: 20,
  strikesPerBurst: 10,
  burstCount: 2,
  burstPauseMs: 500,
  spinDownStrikes: 0,
  spinDownIncMs: 20,
  muted: false,

  quietHoursEnabled: false,
  quietStartHour: 22,
  quietStartMinute: 0,
  quietEndHour: 7,
  quietEndMinute: 0,
  utcOffsetMin: -480,

  strikerIp: '192.168.86.175',
  udpPort: 5005,
  udpRetries: 6,
  udpAckTimeoutMs: 80,
  ringResetMs: 500,
  startupTestRing: false,

  configPollIntervalMs: 15000,
  heartbeatIntervalMs: 60000,
};

export interface NodeStatus {
  role: NodeRole;
  ip: string;
  ssid: string;
  rssi: number;
  uptimeSec: number;
  firmwareVersion: number;
  ringCount: number;
  lastRingAt: number;
  lastAckOk: boolean;
  lastAckLatencyMs: number;
  lastCommandId: number;
  muted: boolean;
  quietActive: boolean;
  ntpSynced: boolean;
  updatedAt: number;
}

export interface RingEvent {
  id: string;
  deviceToken: string;
  role: string;
  source: string;
  acked: boolean;
  attempts: number;
  latencyMs: number;
  suppressedReason: string;
  timestamp: number;
}

export interface FirmwareFileMeta {
  filename: string;
  sha256: string;
  sizeBytes: number;
}

export interface FirmwareBundleMeta {
  version: number;
  bundleSha256: string;
  files: FirmwareFileMeta[];
  totalBytes: number;
  updatedAt: number;
}

export interface StrikePulse {
  index: number;
  onMs: number;
  offMs: number;
  phase: 'spin-up' | 'spin-down';
}

export const TIMEZONE_PRESETS: readonly { label: string; offsetMin: number }[] = [
  { label: 'US Pacific Standard (UTC-8)', offsetMin: -480 },
  { label: 'US Pacific Daylight (UTC-7)', offsetMin: -420 },
  { label: 'US Mountain Standard (UTC-7)', offsetMin: -420 },
  { label: 'US Mountain Daylight (UTC-6)', offsetMin: -360 },
  { label: 'US Central Standard (UTC-6)', offsetMin: -360 },
  { label: 'US Central Daylight (UTC-5)', offsetMin: -300 },
  { label: 'US Eastern Standard (UTC-5)', offsetMin: -300 },
  { label: 'US Eastern Daylight (UTC-4)', offsetMin: -240 },
  { label: 'UTC (UTC+0)', offsetMin: 0 },
];

export function normalizeEmail(raw?: string | null): string {
  return typeof raw === 'string' ? raw.trim().toLowerCase() : '';
}

export function isAllowlistedAdminEmail(email?: string | null, emailVerified?: boolean): boolean {
  if (!emailVerified) return false;
  return ADMIN_ALLOWED_EMAILS.includes(normalizeEmail(email));
}

export function generateDeviceToken(length = 32): string {
  const alphabet = 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789';
  const bytes = new Uint8Array(length);
  crypto.getRandomValues(bytes);
  let out = '';
  for (let i = 0; i < length; i++) {
    out += alphabet[bytes[i] % alphabet.length];
  }
  return out;
}

/**
 * Mirrors `striker_node.compute_strike_schedule()` for the live UI cadence visualizer.
 */
export function computeStrikeSchedule(cfg: DoorbellConfig): StrikePulse[] {
  const onMs = Math.max(10, Math.min(120, Math.round(cfg.pulseOnMs)));
  const startDelay = Math.max(15, Math.min(500, Math.round(cfg.strikeDelayMs)));
  const decMs = Math.max(0, Math.min(100, Math.round(cfg.strikeDecMs)));
  const minDelay = Math.max(15, Math.min(300, Math.round(cfg.minStrikeDelayMs)));
  const strikes = Math.max(1, Math.min(15, Math.round(cfg.strikesPerBurst)));
  const spinDown = Math.max(0, Math.min(5, Math.round(cfg.spinDownStrikes)));
  const spinDownInc = Math.max(0, Math.min(150, Math.round(cfg.spinDownIncMs)));

  const pulses: StrikePulse[] = [];
  let lastDelay = startDelay;
  for (let i = 0; i < strikes; i++) {
    const delay = Math.max(minDelay, startDelay - i * decMs);
    pulses.push({ index: i + 1, onMs, offMs: delay, phase: 'spin-up' });
    lastDelay = delay;
  }
  for (let j = 0; j < spinDown; j++) {
    const delay = Math.min(startDelay, lastDelay + (j + 1) * spinDownInc);
    pulses.push({ index: strikes + j + 1, onMs, offMs: delay, phase: 'spin-down' });
  }
  return pulses;
}
