import { isPlatformBrowser } from '@angular/common';
import { Injectable, PLATFORM_ID, effect, inject, signal } from '@angular/core';

const THEME_STORAGE_KEY = 'pico_doorbell_theme';
export type ConsoleTheme = 'dark' | 'light';

@Injectable({ providedIn: 'root' })
export class ThemeService {
  private readonly platformId = inject(PLATFORM_ID);
  readonly theme = signal<ConsoleTheme>(this.loadInitialTheme());

  constructor() {
    effect(() => {
      const current = this.theme();
      if (!isPlatformBrowser(this.platformId)) return;
      document.documentElement.classList.toggle('light-theme', current === 'light');
      try {
        window.localStorage.setItem(THEME_STORAGE_KEY, current);
      } catch {
        // Ignore storage errors
      }
    });
  }

  toggle(): void {
    this.theme.update((t) => (t === 'dark' ? 'light' : 'dark'));
  }

  private loadInitialTheme(): ConsoleTheme {
    if (!isPlatformBrowser(this.platformId)) return 'dark';
    try {
      const saved = window.localStorage.getItem(THEME_STORAGE_KEY);
      if (saved === 'light' || saved === 'dark') return saved;
    } catch {
      // Ignore storage errors
    }
    return 'dark';
  }
}
