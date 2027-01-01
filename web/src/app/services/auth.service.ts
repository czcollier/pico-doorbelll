import { Injectable, OnDestroy, computed, inject, signal } from '@angular/core';
import { Router } from '@angular/router';
import {
  GoogleAuthProvider,
  Unsubscribe,
  User,
  onAuthStateChanged,
  signInWithPopup,
  signOut,
} from 'firebase/auth';
import { isAllowlistedAdminEmail, normalizeEmail } from '../models/doorbell.models';
import { FirebaseService } from './firebase.service';

@Injectable({ providedIn: 'root' })
export class AuthService implements OnDestroy {
  private readonly firebase = inject(FirebaseService);
  private readonly router = inject(Router);
  private authUnsub: Unsubscribe | null = null;

  readonly user = signal<User | null>(null);
  readonly authReady = signal(false);
  readonly isSigningIn = signal(false);
  readonly authError = signal<string | null>(null);
  readonly showOpenInBrowser = signal(false);

  readonly isAdmin = computed(() => {
    const u = this.user();
    return Boolean(u && isAllowlistedAdminEmail(u.email, u.emailVerified));
  });

  readonly unauthorizedEmail = computed(() => {
    const u = this.user();
    if (!u || this.isAdmin()) return null;
    return normalizeEmail(u.email) || u.uid;
  });

  readonly standaloneUrl: string;

  constructor() {
    if (typeof window !== 'undefined') {
      const url = new URL(window.location.href);
      if (url.hostname === '127.0.0.1') {
        url.hostname = 'localhost';
        window.location.replace(url.toString());
      }
      this.standaloneUrl = url.toString();
      if (window.self !== window.top) {
        this.showOpenInBrowser.set(true);
      }
    } else {
      this.standaloneUrl = '/';
    }

    this.authUnsub = onAuthStateChanged(this.firebase.auth, (user) => {
      this.user.set(user);
      this.authReady.set(true);
      this.isSigningIn.set(false);
      if (user && !isAllowlistedAdminEmail(user.email, user.emailVerified)) {
        this.authError.set(
          `Signed in as ${normalizeEmail(user.email)}, which is not on the authorized administrator list.`
        );
      } else {
        this.authError.set(null);
      }
    });
  }

  ngOnDestroy(): void {
    this.authUnsub?.();
    this.authUnsub = null;
  }

  clearAuthError(): void {
    this.authError.set(null);
  }

  async login(): Promise<void> {
    if (this.isSigningIn()) return;
    if (typeof window !== 'undefined' && window.location.hostname === '127.0.0.1') {
      const url = new URL(window.location.href);
      url.hostname = 'localhost';
      window.location.replace(url.toString());
      return;
    }

    this.authError.set(null);
    this.isSigningIn.set(true);

    const provider = new GoogleAuthProvider();
    provider.setCustomParameters({ prompt: 'select_account' });

    try {
      await signInWithPopup(this.firebase.auth, provider);
    } catch (error: unknown) {
      const code =
        typeof error === 'object' && error !== null && 'code' in error
          ? String((error as { code?: unknown }).code ?? '')
          : '';
      if (
        code === 'auth/popup-blocked' ||
        code === 'auth/popup-closed-by-user' ||
        code === 'auth/cancelled-popup-request' ||
        code === 'auth/unauthorized-domain'
      ) {
        this.showOpenInBrowser.set(true);
      }
      const msg = error instanceof Error ? error.message : 'Google sign-in failed.';
      this.authError.set(msg);
    } finally {
      this.isSigningIn.set(false);
    }
  }

  async logout(): Promise<void> {
    this.authError.set(null);
    try {
      await signOut(this.firebase.auth);
    } finally {
      this.user.set(null);
      await this.router.navigate(['/login'], { replaceUrl: true });
    }
  }
}
