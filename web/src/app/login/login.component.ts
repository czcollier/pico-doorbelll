import { ChangeDetectionStrategy, Component, effect, inject } from '@angular/core';
import { Router } from '@angular/router';
import { AuthService } from '../services/auth.service';
import { FirebaseService } from '../services/firebase.service';

@Component({
  selector: 'db-login',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="min-h-screen flex items-center justify-center px-4 py-10">
      <div class="console-card w-full max-w-md rounded-2xl p-6 sm:p-8 text-center">
        <div
          class="mx-auto mb-4 h-14 w-14 rounded-2xl flex items-center justify-center border border-amber-400/30 bg-amber-500/10"
        >
          <svg
            width="28"
            height="28"
            viewBox="0 0 24 24"
            fill="none"
            stroke="#ecc06c"
            stroke-width="1.9"
            stroke-linecap="round"
            stroke-linejoin="round"
            aria-hidden="true"
          >
            <path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"></path>
            <path d="M13.73 21a2 2 0 0 1-3.46 0"></path>
          </svg>
        </div>

        <h1 class="text-2xl font-black tracking-tight text-[#f5f0e6]">Pico Doorbell</h1>
        <p class="mt-1.5 text-sm text-[#a89f91]">
          Antique Brass Bell Chime &amp; Sensor Administration
        </p>

        @if (firebase.needsConfig) {
          <div
            role="alert"
            class="mt-5 rounded-xl border border-amber-500/40 bg-amber-500/10 px-4 py-3 text-left text-xs text-amber-200"
          >
            <p class="font-bold">Project web configuration pending</p>
            <p class="mt-1 text-amber-200/80">
              Add your web app SDK keys in
              <code class="font-mono">web/src/app/services/firebase-config.ts</code> before
              signing in.
            </p>
          </div>
        }

        @if (auth.authError()) {
          <div
            role="alert"
            class="mt-5 rounded-xl border border-red-500/40 bg-red-500/10 px-4 py-3 text-left text-xs text-red-200"
          >
            {{ auth.authError() }}
          </div>
        }

        @if (auth.unauthorizedEmail()) {
          <div class="mt-5 space-y-3">
            <button
              type="button"
              (click)="auth.logout()"
              class="btn-metal w-full rounded-xl py-3 px-4 text-sm font-bold cursor-pointer"
            >
              Sign Out ({{ auth.unauthorizedEmail() }})
            </button>
          </div>
        } @else {
          <div class="mt-6 space-y-3">
            <button
              type="button"
              (click)="auth.login()"
              [disabled]="auth.isSigningIn() || firebase.needsConfig"
              class="btn-brass w-full rounded-xl py-3 px-4 text-sm inline-flex items-center justify-center gap-2.5 disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
            >
              @if (auth.isSigningIn()) {
                <span
                  class="h-4 w-4 rounded-full border-2 border-black/25 border-t-black animate-spin"
                  aria-hidden="true"
                ></span>
                <span>Signing in…</span>
              } @else {
                <svg
                  width="18"
                  height="18"
                  class="bg-white rounded-full p-0.5 shrink-0"
                  viewBox="0 0 48 48"
                  aria-hidden="true"
                >
                  <path
                    fill="#FFC107"
                    d="M43.611 20.083H42V20H24v8h11.303c-1.649 4.657-6.08 8-11.303 8-6.627 0-12-5.373-12-12s5.373-12 12-12c3.059 0 5.842 1.154 7.961 3.039l5.657-5.657C34.046 6.053 29.268 4 24 4 12.955 4 4 12.955 4 24s8.955 20 20 20 20-8.955 20-20c0-1.341-.138-2.65-.389-3.917z"
                  />
                  <path
                    fill="#FF3D00"
                    d="M6.306 14.691l6.571 4.819C14.655 15.108 18.961 12 24 12c3.059 0 5.842 1.154 7.961 3.039l5.657-5.657C34.046 6.053 29.268 4 24 4 16.318 4 9.656 8.337 6.306 14.691z"
                  />
                  <path
                    fill="#4CAF50"
                    d="M24 44c5.166 0 9.86-1.977 13.409-5.192l-6.19-5.238C29.211 35.091 26.715 36 24 36c-5.202 0-9.619-3.317-11.283-7.946l-6.522 5.025C9.505 39.556 16.227 44 24 44z"
                  />
                  <path
                    fill="#1976D2"
                    d="M43.611 20.083H42V20H24v8h11.303c-.792 2.237-2.19 4.214-4.062 5.565l6.19 5.238C42.873 36.533 44 32.383 44 28c0-1.341-.138-2.65-.389-3.917z"
                  />
                </svg>
                <span>Sign In with Google</span>
              }
            </button>

            @if (auth.showOpenInBrowser()) {
              <a
                [href]="auth.standaloneUrl"
                target="_blank"
                rel="noopener noreferrer"
                class="btn-metal block w-full rounded-xl py-2.5 px-4 text-xs font-bold no-underline"
              >
                Open in Browser to Sign In
              </a>
            }
          </div>
        }

        <p class="mt-6 text-[11px] text-[#a89f91]">
          Access is restricted to authorized household administrators.
        </p>
      </div>
    </div>
  `,
})
export class LoginComponent {
  readonly auth = inject(AuthService);
  readonly firebase = inject(FirebaseService);
  private readonly router = inject(Router);

  constructor() {
    effect(() => {
      if (this.auth.isAdmin()) {
        void this.router.navigate(['/'], { replaceUrl: true });
      }
    });
  }
}
