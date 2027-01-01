import { Injectable } from '@angular/core';
import { FirebaseApp, getApps, initializeApp } from 'firebase/app';
import { Auth, getAuth } from 'firebase/auth';
import { Firestore, getFirestore } from 'firebase/firestore';
import { isFirebaseConfigPlaceholder, resolveFirebaseConfig } from './firebase-config';

export enum OperationType {
  CREATE = 'create',
  UPDATE = 'update',
  DELETE = 'delete',
  LIST = 'list',
  GET = 'get',
  WRITE = 'write',
}

export interface FirestoreErrorInfo {
  error: string;
  operationType: OperationType;
  path: string | null;
  authInfo: {
    userId?: string | null;
    email?: string | null;
    emailVerified?: boolean | null;
    isAnonymous?: boolean | null;
    tenantId?: string | null;
    providerInfo?: { providerId?: string | null; email?: string | null }[];
  };
}

@Injectable({ providedIn: 'root' })
export class FirebaseService {
  readonly app: FirebaseApp;
  readonly auth: Auth;
  readonly firestore: Firestore;
  readonly projectId: string;
  readonly databaseId: string;
  readonly needsConfig: boolean;

  constructor() {
    const cfg = resolveFirebaseConfig();
    this.projectId = cfg.projectId ?? 'pico-doorbell';
    this.databaseId = cfg.firestoreDatabaseId ?? '(default)';
    this.needsConfig = isFirebaseConfigPlaceholder();

    this.app = getApps().length > 0 ? getApps()[0] : initializeApp(cfg);
    this.auth = getAuth(this.app);
    this.firestore =
      this.databaseId && this.databaseId !== '(default)'
        ? getFirestore(this.app, this.databaseId)
        : getFirestore(this.app);
  }

  handleFirestoreError(
    error: unknown,
    operationType: OperationType,
    path: string | null
  ): never {
    const u = this.auth.currentUser;
    const errInfo: FirestoreErrorInfo = {
      error: error instanceof Error ? error.message : String(error),
      operationType,
      path,
      authInfo: {
        userId: u?.uid,
        email: u?.email,
        emailVerified: u?.emailVerified,
        isAnonymous: u?.isAnonymous,
        tenantId: u?.tenantId,
        providerInfo:
          u?.providerData?.map((p) => ({
            providerId: p.providerId,
            email: p.email,
          })) || [],
      },
    };
    console.error('Firestore Error:', JSON.stringify(errInfo));
    throw new Error(JSON.stringify(errInfo));
  }
}
