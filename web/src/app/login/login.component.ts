import { ChangeDetectionStrategy, Component, effect, inject } from '@angular/core';
import { Router } from '@angular/router';
import { AuthService } from '../services/auth.service';
import { FirebaseService } from '../services/firebase.service';
import { ThemeService } from '../services/theme.service';

@Component({
  selector: 'db-login',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="min-h-screen flex items-center justify-center px-4 py-12 relative">
      <button
        type="button"
        (click)="theme.toggle()"
        [attr.aria-label]="theme.theme() === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'"
        class="btn-metal fixed top-4 right-4 w-9 h-9 rounded-lg flex items-center justify-center text-secondary hover:text-accent cursor-pointer"
      >
        @if (theme.theme() === 'dark') {
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
            <circle cx="12" cy="12" r="5" />
            <line x1="12" y1="1" x2="12" y2="3" />
            <line x1="12" y1="21" x2="12" y2="23" />
            <line x1="4.22" y1="4.22" x2="5.64" y2="5.64" />
            <line x1="18.36" y1="18.36" x2="19.78" y2="19.78" />
            <line x1="1" y1="12" x2="3" y2="12" />
            <line x1="21" y1="12" x2="23" y2="12" />
            <line x1="4.22" y1="19.78" x2="5.64" y2="18.36" />
            <line x1="18.36" y1="5.64" x2="19.78" y2="4.22" />
          </svg>
        } @else {
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
            <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" />
          </svg>
        }
      </button>

      <div class="w-full max-w-md bg-card rounded-2xl overflow-hidden animate-in">
        <div class="metal-bar"></div>
        <div class="p-7 sm:p-8 text-center">
          <div
            class="w-14 h-14 mx-auto mb-5 rounded-2xl flex items-center justify-center settings-icon-badge shadow-lg"
            aria-hidden="true"
          >
            <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
              <path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9" />
              <path d="M13.73 21a2 2 0 0 1-3.46 0" />
            </svg>
          </div>

          <h1 class="brand-wordmark text-xl sm:text-2xl text-primary">
            PICO DOORBELL
          </h1>
          <p class="text-[11px] font-extrabold tracking-[0.2em] uppercase text-accent mt-1.5">
            Chime &amp; Sensor Admin Console
          </p>
          <p class="text-xs sm:text-sm text-secondary mt-3 mb-6 leading-relaxed">
            Sign in with your authorized Google account to tune the antique brass chime, manage quiet hours, inspect ring history, and push OTA firmware.
          </p>

          @if (firebase.needsConfig) {
            <div role="alert" class="settings-banner-warning mb-5 p-3 rounded-xl text-left text-xs">
              <p class="font-bold">Project web configuration pending</p>
              <p class="mt-1 opacity-90">
                Add your web app SDK keys in
                <code class="font-mono">web/src/app/services/firebase-config.ts</code>.
              </p>
            </div>
          }

          @if (auth.authError(); as errorMsg) {
            <div
              role="alert"
              aria-live="assertive"
              class="settings-banner-danger mb-5 p-3 rounded-xl text-left flex items-start gap-2.5 text-xs sm:text-sm"
            >
              <svg width="16" height="16" class="shrink-0 mt-0.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" aria-hidden="true">
                <circle cx="12" cy="12" r="10" />
                <line x1="12" y1="8" x2="12" y2="12" />
                <line x1="12" y1="16" x2="12.01" y2="16" />
              </svg>
              <p class="flex-1 font-medium leading-snug">{{ errorMsg }}</p>
              <button
                type="button"
                (click)="auth.clearAuthError()"
                aria-label="Dismiss sign-in error"
                class="shrink-0 p-0.5 rounded hover:bg-red-500/20 cursor-pointer"
              >
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" aria-hidden="true">
                  <line x1="18" y1="6" x2="6" y2="18" />
                  <line x1="6" y1="6" x2="18" y2="18" />
                </svg>
              </button>
            </div>
          }

          @if (auth.unauthorizedEmail()) {
            <button
              type="button"
              (click)="auth.logout()"
              class="btn-metal w-full py-3 px-4 rounded-xl text-sm font-bold cursor-pointer"
            >
              Sign Out ({{ auth.unauthorizedEmail() }})
            </button>
          } @else {
            <button
              id="doorbell-google-signin-btn"
              type="button"
              (click)="auth.login()"
              [disabled]="auth.isSigningIn() || firebase.needsConfig"
              [attr.aria-busy]="auth.isSigningIn()"
              class="btn-brand-cta w-full py-3 px-4 rounded-xl text-sm font-extrabold inline-flex items-center justify-center gap-2.5 disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
            >
              @if (auth.isSigningIn()) {
                <span class="w-4 h-4 rounded-full border-2 border-black/25 border-t-black animate-spin" aria-hidden="true"></span>
                <span>Signing in…</span>
              } @else {
                <svg width="20" height="20" class="bg-white rounded-full p-0.5 shrink-0" viewBox="0 0 48 48" aria-hidden="true">
                  <path fill="#FFC107" d="M43.611 20.083H42V20H24v8h11.303c-1.649 4.657-6.08 8-11.303 8-6.627 0-12-5.373-12-12s5.373-12 12-12c3.059 0 5.842 1.154 7.961 3.039l5.657-5.657C34.046 6.053 29.268 4 24 4 12.955 4 4 12.955 4 24s8.955 20 20 20 20-8.955 20-20c0-1.341-.138-2.65-.389-3.917z" />
                  <path fill="#FF3D00" d="M6.306 14.691l6.571 4.819C14.655 15.108 18.961 12 24 12c3.059 0 5.842 1.154 7.961 3.039l5.657-5.657C34.046 6.053 29.268 4 24 4 16.318 4 9.656 8.337 6.306 14.691z" />
                  <path fill="#4CAF50" d="M24 44c5.166 0 9.86-1.977 13.409-5.192l-6.19-5.238C29.211 35.091 26.715 36 24 36c-5.202 0-9.619-3.317-11.283-7.946l-6.522 5.025C9.505 39.556 16.227 44 24 44z" />
                  <path fill="#1976D2" d="M43.611 20.083H42V20H24v8h11.303c-.792 2.237-2.19 4.214-4.062 5.565l6.19 5.238C42.873 36.533 44 32.383 44 28c0-1.341-.138-2.65-.389-3.917z" />
                </svg>
                <span>Sign In with Google</span>
              }
            </button>

            @if (auth.showOpenInBrowser()) {
              <a
                [href]="auth.standaloneUrl"
                target="_blank"
                rel="noopener noreferrer"
                class="btn-metal block w-full mt-2.5 py-2.5 px-4 rounded-xl text-xs font-bold no-underline"
              >
                Open in Browser to Sign In
              </a>
            }
          }

          <p class="text-[11px] text-secondary mt-5">
            Access is restricted to authorized household administrators.
          </p>
        </div>
      </div>
    </div>
  `,
})
export class LoginComponent {
  readonly auth = inject(AuthService);
  readonly firebase = inject(FirebaseService);
  readonly theme = inject(ThemeService);
  private readonly router = inject(Router);

  constructor() {
    effect(() => {
      if (this.auth.isAdmin()) {
        void this.router.navigate(['/'], { replaceUrl: true });
      }
    });
  }
}
