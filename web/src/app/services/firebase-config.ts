import type { FirebaseOptions } from 'firebase/app';

export interface DoorbellFirebaseConfig extends FirebaseOptions {
  firestoreDatabaseId?: string;
}

/**
 * Firebase Web App SDK configuration for the `pico-doorbell` Firebase project
 * (Project Number: 455796405605).
 *
 * Keep `authDomain` on `pico-doorbell.firebaseapp.com` so `signInWithPopup`
 * uses Firebase's default pre-authorized OAuth redirect URI
 * (`https://pico-doorbell.firebaseapp.com/__/auth/handler`) across
 * `pico-doorbell.web.app`, `pico-doorbell.firebaseapp.com`, and `localhost`.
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

export function isFirebaseConfigPlaceholder(): boolean {
  const key = PICO_DOORBELL_FIREBASE_CONFIG.apiKey ?? '';
  return !key || key.startsWith('REPLACE_WITH_');
}

export function resolveFirebaseConfig(): DoorbellFirebaseConfig {
  return { ...PICO_DOORBELL_FIREBASE_CONFIG };
}
