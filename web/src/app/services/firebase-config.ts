import type { FirebaseOptions } from 'firebase/app';

export interface DoorbellFirebaseConfig extends FirebaseOptions {
  firestoreDatabaseId?: string;
}

/**
 * Firebase Web App SDK configuration for the `pico-doorbell` Firebase project
 * (Project Number: 455796405605).
 */
export const PICO_DOORBELL_FIREBASE_CONFIG: Readonly<DoorbellFirebaseConfig> = {
  apiKey: 'AIzaSyB5yVgT0eY02KS3XNY10cN24zKjxUBO3ZE',
  authDomain: 'pico-doorbell.firebaseapp.com',
  projectId: 'pico-doorbell',
  storageBucket: 'pico-doorbell.firebasestorage.app',
  messagingSenderId: '455796405605',
  appId: '1:455796405605:web:9e5f62d712475fd800dd8c',
  measurementId: 'G-JXSDV19ZJ3',
  firestoreDatabaseId: '(default)',
};

const KNOWN_HOSTING_DOMAINS = new Set([
  'pico-doorbell.web.app',
  'pico-doorbell.firebaseapp.com',
]);

export function isFirebaseConfigPlaceholder(): boolean {
  const key = PICO_DOORBELL_FIREBASE_CONFIG.apiKey ?? '';
  return !key || key.startsWith('REPLACE_WITH_');
}

export function resolveFirebaseConfig(rawHostname?: string): DoorbellFirebaseConfig {
  const config: DoorbellFirebaseConfig = { ...PICO_DOORBELL_FIREBASE_CONFIG };
  const hostname =
    rawHostname ?? (typeof window !== 'undefined' ? window.location.hostname : '');
  if (hostname === 'localhost' || hostname === '127.0.0.1') {
    config.authDomain = `${config.projectId}.firebaseapp.com`;
  } else if (KNOWN_HOSTING_DOMAINS.has(hostname)) {
    config.authDomain = hostname;
  }
  return config;
}
