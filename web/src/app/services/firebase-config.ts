import type { FirebaseOptions } from 'firebase/app';

export interface DoorbellFirebaseConfig extends FirebaseOptions {
  firestoreDatabaseId?: string;
}

/**
 * Firebase Web App SDK configuration for the `pico-doorbell` Firebase project.
 * After registering the Web App in Firebase Console (or via `gcloud alpha firebase apps sdk-config`),
 * replace the placeholder values below with your project's actual Web App config.
 */
export const PICO_DOORBELL_FIREBASE_CONFIG: Readonly<DoorbellFirebaseConfig> = {
  projectId: 'pico-doorbell',
  appId: 'REPLACE_WITH_FIREBASE_APP_ID',
  apiKey: 'REPLACE_WITH_FIREBASE_API_KEY',
  authDomain: 'pico-doorbell.firebaseapp.com',
  storageBucket: 'pico-doorbell.firebasestorage.app',
  messagingSenderId: 'REPLACE_WITH_MESSAGING_SENDER_ID',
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
