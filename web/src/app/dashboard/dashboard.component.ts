import { CommonModule } from '@angular/common';
import { ChangeDetectionStrategy, Component, computed, effect, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import {
  DEFAULT_DOORBELL_CONFIG,
  DoorbellConfig,
  NodeRole,
  NodeStatus,
  TIMEZONE_PRESETS,
  computeStrikeSchedule,
} from '../models/doorbell.models';
import { AuthService } from '../services/auth.service';
import { DoorbellService } from '../services/doorbell.service';
import { FirmwareOtaService, StagedFirmwareFile } from '../services/firmware-ota.service';
import { ThemeService } from '../services/theme.service';

type SettingsPanel = 'nodes' | 'chime' | 'quiet' | 'network' | 'history' | 'ota' | 'provisioning';

@Component({
  selector: 'db-dashboard',
  imports: [CommonModule, FormsModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <!-- Persistent Top Nav (matching workout-timer / pw-config-portal shell) -->
    <header class="app-top-nav sticky top-0 z-40">
      <div class="max-w-3xl mx-auto px-3 sm:px-5 h-14 flex items-center justify-between gap-2">
        <div class="flex items-center gap-2.5 min-w-0">
          <div class="settings-icon-badge w-8 h-8 rounded-lg flex items-center justify-center shrink-0">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9" />
              <path d="M13.73 21a2 2 0 0 1-3.46 0" />
            </svg>
          </div>
          <span class="brand-wordmark text-xs sm:text-sm text-primary truncate">
            PICO DOORBELL
          </span>
        </div>

        <div class="flex items-center gap-2 shrink-0">
          <button
            type="button"
            (click)="doorbell.sendCommand('striker', 'test_ring')"
            [disabled]="doorbell.commandPending() !== null"
            class="btn-brand-cta px-3 py-1.5 rounded-lg text-xs font-extrabold cursor-pointer disabled:opacity-50"
          >
            Test Ring
          </button>

          <button
            type="button"
            (click)="theme.toggle()"
            [attr.aria-label]="theme.theme() === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'"
            class="btn-metal w-8 h-8 rounded-lg flex items-center justify-center text-secondary hover:text-accent cursor-pointer"
          >
            @if (theme.theme() === 'dark') {
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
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
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
                <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" />
              </svg>
            }
          </button>

          <button
            type="button"
            (click)="auth.logout()"
            class="btn-metal px-2.5 py-1.5 rounded-lg text-xs font-bold cursor-pointer"
            [title]="auth.user()?.email || 'Sign out'"
          >
            Sign Out
          </button>
        </div>
      </div>
    </header>

    <main class="relative w-full max-w-3xl mx-auto px-3 py-5 sm:px-5 sm:py-6 pb-20">
      <!-- Centered Settings-Style Header -->
      <div class="mb-5 text-center space-y-2 animate-in">
        <h1 class="text-lg sm:text-xl font-black text-primary tracking-tight">
          Doorbell Settings &amp; Control
        </h1>
        <p class="text-xs text-secondary">
          Antique brass striker tuning, 24V AC sensor diagnostics, quiet hours &amp; multi-file OTA
        </p>

        <div class="flex items-center justify-center gap-2 flex-wrap pt-1">
          @for (node of nodeCards(); track node.role) {
            <span
              class="px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider rounded-full border"
              [class.status-pill-success]="node.online"
              [class.status-pill-neutral]="!node.online"
            >
              {{ node.role }}: {{ node.online ? 'Online' : 'Offline' }}
            </span>
          }
          <span
            class="px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider rounded-full border"
            [class.status-pill-danger]="draft().muted"
            [class.status-pill-success]="!draft().muted"
          >
            {{ draft().muted ? 'Bell Muted' : 'Bell Active' }}
          </span>
          @if (draft().quietHoursEnabled) {
            <span class="status-pill-info px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider rounded-full border">
              Quiet {{ formatTimeInput(draft().quietStartHour, draft().quietStartMinute) }}–{{ formatTimeInput(draft().quietEndHour, draft().quietEndMinute) }}
            </span>
          }
        </div>
      </div>

      <!-- Feedback Banners -->
      @if (doorbell.error()) {
        <div role="alert" class="settings-banner-danger mb-4 p-3 rounded-xl text-xs font-medium animate-in">
          {{ doorbell.error() }}
        </div>
      }
      @if (doorbell.notice()) {
        <div class="settings-banner-success mb-4 p-3 rounded-xl text-xs font-medium animate-in">
          {{ doorbell.notice() }}
        </div>
      }

      <div class="space-y-6 animate-in">
        <!-- GROUP 1: HARDWARE & LIVE NODES -->
        <section aria-label="Hardware and Live Nodes" class="space-y-2.5">
          <p class="text-[11px] font-extrabold uppercase tracking-widest text-accent px-1">
            Hardware &amp; Live Status
          </p>

          <!-- Panel: Nodes & Quick Actions -->
          <div class="bg-card settings-card rounded-xl overflow-hidden" [class.settings-card--open]="isOpen('nodes')">
            <button
              type="button"
              (click)="togglePanel('nodes')"
              [attr.aria-expanded]="isOpen('nodes')"
              class="settings-accordion-trigger w-full px-3.5 py-3 sm:px-4 sm:py-3.5 text-left flex items-center justify-between gap-3 select-none cursor-pointer"
            >
              <div class="flex items-center gap-3 min-w-0">
                <div class="settings-icon-badge p-2 rounded-xl shrink-0">
                  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                    <path d="M5 12.55a11 11 0 0 1 14.08 0" />
                    <path d="M1.42 9a16 16 0 0 1 21.16 0" />
                    <path d="M8.53 16.11a6 6 0 0 1 6.95 0" />
                    <circle cx="12" cy="20" r="1" fill="currentColor" />
                  </svg>
                </div>
                <div class="min-w-0">
                  <h2 class="text-sm sm:text-[15px] font-extrabold text-primary tracking-tight leading-tight">
                    Striker &amp; Sensor Nodes
                  </h2>
                  <p class="text-xs text-secondary truncate mt-0.5">
                    Live LAN IPs, Wi-Fi RSSI, remote test strikes, reboot &amp; captive portal
                  </p>
                </div>
              </div>
              <svg
                width="16"
                height="16"
                class="transition-transform duration-300 shrink-0"
                [class.rotate-180]="isOpen('nodes')"
                [class.text-accent]="isOpen('nodes')"
                [class.text-secondary]="!isOpen('nodes')"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="2.5"
                aria-hidden="true"
              >
                <polyline points="6 9 12 15 18 9" />
              </svg>
            </button>

            @if (isOpen('nodes')) {
              <div class="px-3.5 pb-4 pt-1 sm:px-4 space-y-2.5 border-t border-[var(--border-subtle)]">
                @for (node of nodeCards(); track node.role) {
                  <div class="settings-nested-row p-3.5 rounded-xl space-y-3">
                    <div class="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <div class="flex items-center gap-2 flex-wrap">
                          <span class="text-sm font-extrabold text-primary">{{ node.title }}</span>
                          <span
                            class="px-2 py-0.5 text-[10px] font-bold uppercase rounded-full border"
                            [class.status-pill-success]="node.online"
                            [class.status-pill-neutral]="!node.online"
                          >
                            {{ node.online ? 'ONLINE' : 'OFFLINE' }}
                          </span>
                          <span class="status-pill-warning px-2 py-0.5 text-[10px] font-bold font-mono rounded-full border">
                            FW v{{ node.status?.firmwareVersion ?? 0 }}
                          </span>
                          @if (node.status?.quietActive) {
                            <span class="status-pill-info px-2 py-0.5 text-[10px] font-bold uppercase rounded-full border">
                              QUIET
                            </span>
                          }
                        </div>
                        <p class="text-[11px] text-secondary mt-0.5">{{ node.subtitle }}</p>
                      </div>

                      <div class="flex flex-wrap gap-1.5">
                        <button
                          type="button"
                          (click)="doorbell.sendCommand(node.role, 'test_ring')"
                          [disabled]="doorbell.commandPending() !== null"
                          class="btn-primary-glow px-2.5 py-1.5 rounded-lg text-[11px] font-bold cursor-pointer disabled:opacity-50"
                        >
                          {{ node.role === 'striker' ? 'Strike Test' : 'UDP Test' }}
                        </button>
                        <button
                          type="button"
                          (click)="doorbell.sendCommand(node.role, 'start_portal')"
                          [disabled]="doorbell.commandPending() !== null"
                          class="btn-metal px-2.5 py-1.5 rounded-lg text-[11px] font-bold cursor-pointer disabled:opacity-50"
                        >
                          Wi-Fi Portal
                        </button>
                        <button
                          type="button"
                          (click)="doorbell.sendCommand(node.role, 'reboot')"
                          [disabled]="doorbell.commandPending() !== null"
                          class="btn-metal px-2.5 py-1.5 rounded-lg text-[11px] font-bold cursor-pointer disabled:opacity-50"
                        >
                          Reboot
                        </button>
                      </div>
                    </div>

                    @if (node.status; as st) {
                      <div class="grid grid-cols-2 sm:grid-cols-4 gap-2 pt-2 border-t border-[var(--border-subtle)] text-[11px]">
                        <div>
                          <div class="text-secondary uppercase tracking-wider text-[10px] font-bold">LAN IP</div>
                          <div class="font-mono font-semibold text-primary mt-0.5">{{ st.ip || '—' }}</div>
                        </div>
                        <div>
                          <div class="text-secondary uppercase tracking-wider text-[10px] font-bold">Wi-Fi / RSSI</div>
                          <div class="font-mono font-semibold text-primary mt-0.5 truncate">{{ st.ssid || '—' }} ({{ st.rssi }} dBm)</div>
                        </div>
                        <div>
                          <div class="text-secondary uppercase tracking-wider text-[10px] font-bold">Uptime / Rings</div>
                          <div class="font-mono font-semibold text-primary mt-0.5">{{ formatUptime(st.uptimeSec) }} &bull; {{ st.ringCount }}</div>
                        </div>
                        <div>
                          <div class="text-secondary uppercase tracking-wider text-[10px] font-bold">Heartbeat</div>
                          <div class="font-mono font-semibold text-primary mt-0.5">{{ formatShortTime(st.updatedAt) }}</div>
                        </div>
                      </div>
                    } @else {
                      <p class="text-xs text-secondary italic pt-1">
                        Awaiting first heartbeat — open Node Provisioning below to copy <code class="font-mono">wifi.json</code> onto this Pico W.
                      </p>
                    }
                  </div>
                }
              </div>
            }
          </div>
        </section>

        <!-- GROUP 2: CHIME & SCHEDULE -->
        <section aria-label="Chime and Schedule" class="space-y-2.5">
          <p class="text-[11px] font-extrabold uppercase tracking-widest text-accent px-1">
            Chime &amp; Schedule
          </p>

          <!-- Panel: Antique Rotary Chime Tuner -->
          <div class="bg-card settings-card rounded-xl overflow-hidden" [class.settings-card--open]="isOpen('chime')">
            <button
              type="button"
              (click)="togglePanel('chime')"
              [attr.aria-expanded]="isOpen('chime')"
              class="settings-accordion-trigger w-full px-3.5 py-3 sm:px-4 sm:py-3.5 text-left flex items-center justify-between gap-3 select-none cursor-pointer"
            >
              <div class="flex items-center gap-3 min-w-0">
                <div class="settings-icon-badge p-2 rounded-xl shrink-0">
                  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                    <line x1="4" y1="21" x2="4" y2="14" />
                    <line x1="4" y1="10" x2="4" y2="3" />
                    <line x1="12" y1="21" x2="12" y2="12" />
                    <line x1="12" y1="8" x2="12" y2="3" />
                    <line x1="20" y1="21" x2="20" y2="16" />
                    <line x1="20" y1="12" x2="20" y2="3" />
                    <line x1="1" y1="14" x2="7" y2="14" />
                    <line x1="9" y1="8" x2="15" y2="8" />
                    <line x1="17" y1="16" x2="23" y2="16" />
                  </svg>
                </div>
                <div class="min-w-0">
                  <h2 class="text-sm sm:text-[15px] font-extrabold text-primary tracking-tight leading-tight">
                    Antique Rotary Chime Tuner
                  </h2>
                  <p class="text-xs text-secondary truncate mt-0.5">
                    {{ draft().strikesPerBurst }} strikes &times; {{ draft().burstCount }} bursts &bull; {{ draft().pulseOnMs }}ms pulse &bull; -{{ draft().strikeDecMs }}ms spin-up
                  </p>
                </div>
              </div>
              <div class="flex items-center gap-2 shrink-0">
                <span class="status-pill-warning px-2 py-0.5 text-[10px] font-mono font-bold rounded-full border hidden sm:inline">
                  ~{{ totalChimeDurationMs() }}ms
                </span>
                <svg
                  width="16"
                  height="16"
                  class="transition-transform duration-300 shrink-0"
                  [class.rotate-180]="isOpen('chime')"
                  [class.text-accent]="isOpen('chime')"
                  [class.text-secondary]="!isOpen('chime')"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="2.5"
                  aria-hidden="true"
                >
                  <polyline points="6 9 12 15 18 9" />
                </svg>
              </div>
            </button>

            @if (isOpen('chime')) {
              <div class="px-3.5 pb-4 pt-3 sm:px-4 space-y-4 border-t border-[var(--border-subtle)]">
                <!-- Mute Switch Row -->
                <div class="settings-nested-row p-3 rounded-xl flex items-center justify-between gap-3">
                  <div>
                    <div class="text-xs sm:text-sm font-bold text-primary">Mute Physical Bell</div>
                    <p class="text-[11px] text-secondary">
                      Suppresses all incoming doorbell rings (Test Ring still fires for tuning).
                    </p>
                  </div>
                  <button
                    type="button"
                    role="switch"
                    [attr.aria-checked]="draft().muted"
                    (click)="toggleMuteQuick()"
                    [disabled]="doorbell.saving()"
                    class="settings-switch"
                  >
                    <span class="settings-switch-thumb"></span>
                  </button>
                </div>

                <!-- Live Rotary Cadence Visualizer -->
                <div class="glass-accent-panel rounded-xl p-3.5 space-y-2">
                  <div class="flex items-center justify-between text-[11px] text-secondary">
                    <span class="font-semibold text-primary">
                      Burst Cadence ({{ strikeSchedule().length }} strikes &times; {{ draft().burstCount }})
                    </span>
                    <span class="font-mono text-accent font-bold">
                      {{ strikeSchedule()[0]?.offMs }}ms &rarr; {{ strikeSchedule()[strikeSchedule().length - 1]?.offMs }}ms gap
                    </span>
                  </div>
                  <div class="flex items-center gap-1 overflow-x-auto py-1">
                    @for (pulse of strikeSchedule(); track pulse.index; let last = $last) {
                      <div class="flex items-center gap-1 shrink-0">
                        <div
                          class="h-7 rounded-md flex items-center justify-center text-[10px] font-mono font-extrabold text-[#090c12] px-1.5 shadow-sm"
                          [style.background]="pulse.phase === 'spin-up' ? 'linear-gradient(135deg, #fde047, #eab308)' : 'linear-gradient(135deg, #fef08a, #facc15)'"
                          [style.min-width.px]="Math.max(24, pulse.onMs * 0.55)"
                          [title]="'Strike #' + pulse.index + ': ' + pulse.onMs + 'ms ON'"
                        >
                          {{ pulse.onMs }}
                        </div>
                        @if (!last) {
                          <div
                            class="h-1.5 rounded-full bg-current opacity-20"
                            [style.width.px]="Math.max(10, pulse.offMs * 0.45)"
                            [title]="'Gap: ' + pulse.offMs + 'ms OFF'"
                          ></div>
                        }
                      </div>
                    }
                  </div>
                </div>

                <!-- Sliders -->
                <div class="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                  <label class="settings-nested-row p-3 rounded-xl block space-y-2">
                    <div class="flex justify-between text-xs">
                      <span class="font-semibold text-secondary">Pulse ON (Solenoid)</span>
                      <span class="font-mono font-bold text-primary">{{ draft().pulseOnMs }} ms</span>
                    </div>
                    <input type="range" min="10" max="100" step="2" [ngModel]="draft().pulseOnMs" (ngModelChange)="patchDraft({ pulseOnMs: +$event })" class="settings-range" />
                  </label>

                  <label class="settings-nested-row p-3 rounded-xl block space-y-2">
                    <div class="flex justify-between text-xs">
                      <span class="font-semibold text-secondary">Initial Strike Gap</span>
                      <span class="font-mono font-bold text-primary">{{ draft().strikeDelayMs }} ms</span>
                    </div>
                    <input type="range" min="20" max="200" step="2" [ngModel]="draft().strikeDelayMs" (ngModelChange)="patchDraft({ strikeDelayMs: +$event })" class="settings-range" />
                  </label>

                  <label class="settings-nested-row p-3 rounded-xl block space-y-2">
                    <div class="flex justify-between text-xs">
                      <span class="font-semibold text-secondary">Spin-Up Decrement / Strike</span>
                      <span class="font-mono font-bold text-accent">-{{ draft().strikeDecMs }} ms</span>
                    </div>
                    <input type="range" min="0" max="30" step="1" [ngModel]="draft().strikeDecMs" (ngModelChange)="patchDraft({ strikeDecMs: +$event })" class="settings-range" />
                  </label>

                  <label class="settings-nested-row p-3 rounded-xl block space-y-2">
                    <div class="flex justify-between text-xs">
                      <span class="font-semibold text-secondary">Minimum Gap Floor</span>
                      <span class="font-mono font-bold text-primary">{{ draft().minStrikeDelayMs }} ms</span>
                    </div>
                    <input type="range" min="15" max="100" step="1" [ngModel]="draft().minStrikeDelayMs" (ngModelChange)="patchDraft({ minStrikeDelayMs: +$event })" class="settings-range" />
                  </label>

                  <label class="settings-nested-row p-3 rounded-xl block space-y-2">
                    <div class="flex justify-between text-xs">
                      <span class="font-semibold text-secondary">Strikes / Burst</span>
                      <span class="font-mono font-bold text-primary">{{ draft().strikesPerBurst }}</span>
                    </div>
                    <input type="range" min="1" max="15" step="1" [ngModel]="draft().strikesPerBurst" (ngModelChange)="patchDraft({ strikesPerBurst: +$event })" class="settings-range" />
                  </label>

                  <label class="settings-nested-row p-3 rounded-xl block space-y-2">
                    <div class="flex justify-between text-xs">
                      <span class="font-semibold text-secondary">Bursts / Ring</span>
                      <span class="font-mono font-bold text-primary">{{ draft().burstCount }}</span>
                    </div>
                    <input type="range" min="1" max="4" step="1" [ngModel]="draft().burstCount" (ngModelChange)="patchDraft({ burstCount: +$event })" class="settings-range" />
                  </label>

                  <label class="settings-nested-row p-3 rounded-xl block space-y-2">
                    <div class="flex justify-between text-xs">
                      <span class="font-semibold text-secondary">Pause Between Bursts</span>
                      <span class="font-mono font-bold text-primary">{{ draft().burstPauseMs }} ms</span>
                    </div>
                    <input type="range" min="150" max="1500" step="50" [ngModel]="draft().burstPauseMs" (ngModelChange)="patchDraft({ burstPauseMs: +$event })" class="settings-range" />
                  </label>

                  <label class="settings-nested-row p-3 rounded-xl block space-y-2">
                    <div class="flex justify-between text-xs">
                      <span class="font-semibold text-secondary">Spin-Down Coast Strikes</span>
                      <span class="font-mono font-bold text-primary">{{ draft().spinDownStrikes }} (+{{ draft().spinDownIncMs }}ms)</span>
                    </div>
                    <input type="range" min="0" max="4" step="1" [ngModel]="draft().spinDownStrikes" (ngModelChange)="patchDraft({ spinDownStrikes: +$event })" class="settings-range" />
                  </label>
                </div>

                <div class="flex flex-wrap items-center justify-end gap-2 pt-2 border-t border-[var(--border-subtle)]">
                  <button type="button" (click)="resetDraftFromLive()" class="btn-metal px-3.5 py-2 rounded-lg text-xs font-bold cursor-pointer">
                    Discard
                  </button>
                  <button type="button" (click)="saveAllConfig(false)" [disabled]="doorbell.saving()" class="btn-metal px-3.5 py-2 rounded-lg text-xs font-bold cursor-pointer disabled:opacity-50">
                    Save Config
                  </button>
                  <button type="button" (click)="saveAllConfig(true)" [disabled]="doorbell.saving()" class="btn-brand-cta px-4 py-2 rounded-lg text-xs font-extrabold cursor-pointer disabled:opacity-50">
                    Save &amp; Test Strike
                  </button>
                </div>
              </div>
            }
          </div>

          <!-- Panel: Quiet Hours -->
          <div class="bg-card settings-card rounded-xl overflow-hidden" [class.settings-card--open]="isOpen('quiet')">
            <button
              type="button"
              (click)="togglePanel('quiet')"
              [attr.aria-expanded]="isOpen('quiet')"
              class="settings-accordion-trigger w-full px-3.5 py-3 sm:px-4 sm:py-3.5 text-left flex items-center justify-between gap-3 select-none cursor-pointer"
            >
              <div class="flex items-center gap-3 min-w-0">
                <div class="settings-icon-badge p-2 rounded-xl shrink-0">
                  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                    <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" />
                  </svg>
                </div>
                <div class="min-w-0">
                  <h2 class="text-sm sm:text-[15px] font-extrabold text-primary tracking-tight leading-tight">
                    Quiet Hours Schedule
                  </h2>
                  <p class="text-xs text-secondary truncate mt-0.5">
                    {{ draft().quietHoursEnabled ? 'Active ' + formatTimeInput(draft().quietStartHour, draft().quietStartMinute) + ' to ' + formatTimeInput(draft().quietEndHour, draft().quietEndMinute) : 'Disabled — bell rings at all hours' }}
                  </p>
                </div>
              </div>
              <svg
                width="16"
                height="16"
                class="transition-transform duration-300 shrink-0"
                [class.rotate-180]="isOpen('quiet')"
                [class.text-accent]="isOpen('quiet')"
                [class.text-secondary]="!isOpen('quiet')"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="2.5"
                aria-hidden="true"
              >
                <polyline points="6 9 12 15 18 9" />
              </svg>
            </button>

            @if (isOpen('quiet')) {
              <div class="px-3.5 pb-4 pt-3 sm:px-4 space-y-3.5 border-t border-[var(--border-subtle)]">
                <div class="settings-nested-row p-3 rounded-xl flex items-center justify-between gap-3">
                  <div>
                    <div class="text-xs sm:text-sm font-bold text-primary">Enable Quiet Hours</div>
                    <p class="text-[11px] text-secondary">
                      Suppresses physical strikes overnight while still logging ring history.
                    </p>
                  </div>
                  <button
                    type="button"
                    role="switch"
                    [attr.aria-checked]="draft().quietHoursEnabled"
                    (click)="patchDraft({ quietHoursEnabled: !draft().quietHoursEnabled })"
                    class="settings-switch"
                  >
                    <span class="settings-switch-thumb"></span>
                  </button>
                </div>

                <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  <label class="block space-y-1">
                    <span class="block text-[11px] font-bold uppercase tracking-wider text-secondary">Start (Local)</span>
                    <input
                      type="time"
                      [ngModel]="formatTimeInput(draft().quietStartHour, draft().quietStartMinute)"
                      (ngModelChange)="setQuietTime('start', $event)"
                      class="settings-nested-input w-full rounded-lg px-3 py-2 font-mono text-xs"
                    />
                  </label>
                  <label class="block space-y-1">
                    <span class="block text-[11px] font-bold uppercase tracking-wider text-secondary">End (Local)</span>
                    <input
                      type="time"
                      [ngModel]="formatTimeInput(draft().quietEndHour, draft().quietEndMinute)"
                      (ngModelChange)="setQuietTime('end', $event)"
                      class="settings-nested-input w-full rounded-lg px-3 py-2 font-mono text-xs"
                    />
                  </label>
                  <label class="block space-y-1">
                    <span class="block text-[11px] font-bold uppercase tracking-wider text-secondary">Timezone</span>
                    <select
                      [ngModel]="draft().utcOffsetMin"
                      (ngModelChange)="patchDraft({ utcOffsetMin: +$event })"
                      class="settings-nested-input w-full rounded-lg px-2.5 py-2 text-xs"
                    >
                      @for (tz of timezonePresets; track tz.label) {
                        <option [ngValue]="tz.offsetMin">{{ tz.label }}</option>
                      }
                    </select>
                  </label>
                </div>

                <div class="flex justify-end pt-1">
                  <button type="button" (click)="saveAllConfig(false)" [disabled]="doorbell.saving()" class="btn-brand-cta px-4 py-2 rounded-lg text-xs font-extrabold cursor-pointer disabled:opacity-50">
                    Save Quiet Hours
                  </button>
                </div>
              </div>
            }
          </div>
        </section>

        <!-- GROUP 3: NETWORK, HISTORY & FIRMWARE -->
        <section aria-label="Network, History and Firmware" class="space-y-2.5">
          <p class="text-[11px] font-extrabold uppercase tracking-widest text-accent px-1">
            Network, Logs &amp; Firmware
          </p>

          <!-- Panel: Sensor & Local UDP -->
          <div class="bg-card settings-card rounded-xl overflow-hidden" [class.settings-card--open]="isOpen('network')">
            <button
              type="button"
              (click)="togglePanel('network')"
              [attr.aria-expanded]="isOpen('network')"
              class="settings-accordion-trigger w-full px-3.5 py-3 sm:px-4 sm:py-3.5 text-left flex items-center justify-between gap-3 select-none cursor-pointer"
            >
              <div class="flex items-center gap-3 min-w-0">
                <div class="settings-icon-badge p-2 rounded-xl shrink-0">
                  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                    <rect x="2" y="2" width="20" height="8" rx="2" />
                    <rect x="2" y="14" width="20" height="8" rx="2" />
                    <line x1="6" y1="6" x2="6.01" y2="6" />
                    <line x1="6" y1="18" x2="6.01" y2="18" />
                  </svg>
                </div>
                <div class="min-w-0">
                  <h2 class="text-sm sm:text-[15px] font-extrabold text-primary tracking-tight leading-tight">
                    Sensor &amp; Local LAN UDP
                  </h2>
                  <p class="text-xs text-secondary truncate mt-0.5 font-mono">
                    {{ draft().strikerIp }}:{{ draft().udpPort }} &bull; {{ draft().udpRetries }} retries &times; {{ draft().udpAckTimeoutMs }}ms
                  </p>
                </div>
              </div>
              <svg
                width="16"
                height="16"
                class="transition-transform duration-300 shrink-0"
                [class.rotate-180]="isOpen('network')"
                [class.text-accent]="isOpen('network')"
                [class.text-secondary]="!isOpen('network')"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="2.5"
                aria-hidden="true"
              >
                <polyline points="6 9 12 15 18 9" />
              </svg>
            </button>

            @if (isOpen('network')) {
              <div class="px-3.5 pb-4 pt-3 sm:px-4 space-y-3.5 border-t border-[var(--border-subtle)]">
                @if (doorbell.strikerStatus()?.ip; as liveIp) {
                  @if (liveIp !== draft().strikerIp) {
                    <div class="settings-banner-warning p-3 rounded-xl flex items-center justify-between gap-2 text-xs">
                      <span>Striker is currently reporting LAN IP <code class="font-mono font-bold">{{ liveIp }}</code></span>
                      <button type="button" (click)="patchDraft({ strikerIp: liveIp })" class="btn-metal px-2.5 py-1 rounded-lg text-[11px] font-bold cursor-pointer">
                        Sync IP
                      </button>
                    </div>
                  }
                }

                <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <label class="block space-y-1">
                    <span class="block text-[11px] font-bold uppercase tracking-wider text-secondary">Striker LAN IP</span>
                    <input type="text" [ngModel]="draft().strikerIp" (ngModelChange)="patchDraft({ strikerIp: $event })" class="settings-nested-input w-full rounded-lg px-3 py-2 font-mono text-xs" />
                  </label>
                  <label class="block space-y-1">
                    <span class="block text-[11px] font-bold uppercase tracking-wider text-secondary">UDP Port</span>
                    <input type="number" min="1024" max="65535" [ngModel]="draft().udpPort" (ngModelChange)="patchDraft({ udpPort: +$event })" class="settings-nested-input w-full rounded-lg px-3 py-2 font-mono text-xs" />
                  </label>
                  <label class="block space-y-1">
                    <span class="block text-[11px] font-bold uppercase tracking-wider text-secondary">UDP Retries</span>
                    <input type="number" min="1" max="15" [ngModel]="draft().udpRetries" (ngModelChange)="patchDraft({ udpRetries: +$event })" class="settings-nested-input w-full rounded-lg px-3 py-2 font-mono text-xs" />
                  </label>
                  <label class="block space-y-1">
                    <span class="block text-[11px] font-bold uppercase tracking-wider text-secondary">ACK Timeout (ms)</span>
                    <input type="number" min="20" max="500" [ngModel]="draft().udpAckTimeoutMs" (ngModelChange)="patchDraft({ udpAckTimeoutMs: +$event })" class="settings-nested-input w-full rounded-lg px-3 py-2 font-mono text-xs" />
                  </label>
                  <label class="block space-y-1">
                    <span class="block text-[11px] font-bold uppercase tracking-wider text-secondary">AC Zero-Cross Reset (ms)</span>
                    <input type="number" min="100" max="5000" [ngModel]="draft().ringResetMs" (ngModelChange)="patchDraft({ ringResetMs: +$event })" class="settings-nested-input w-full rounded-lg px-3 py-2 font-mono text-xs" />
                  </label>
                  <div class="settings-nested-row p-2.5 rounded-lg flex items-center justify-between gap-2 self-end">
                    <span class="text-xs font-semibold text-primary">Test ring on sensor boot</span>
                    <button
                      type="button"
                      role="switch"
                      [attr.aria-checked]="draft().startupTestRing"
                      (click)="patchDraft({ startupTestRing: !draft().startupTestRing })"
                      class="settings-switch"
                    >
                      <span class="settings-switch-thumb"></span>
                    </button>
                  </div>
                </div>

                <div class="flex justify-end pt-1">
                  <button type="button" (click)="saveAllConfig(false)" [disabled]="doorbell.saving()" class="btn-brand-cta px-4 py-2 rounded-lg text-xs font-extrabold cursor-pointer disabled:opacity-50">
                    Save Network Settings
                  </button>
                </div>
              </div>
            }
          </div>

          <!-- Panel: Ring History -->
          <div class="bg-card settings-card rounded-xl overflow-hidden" [class.settings-card--open]="isOpen('history')">
            <button
              type="button"
              (click)="togglePanel('history')"
              [attr.aria-expanded]="isOpen('history')"
              class="settings-accordion-trigger w-full px-3.5 py-3 sm:px-4 sm:py-3.5 text-left flex items-center justify-between gap-3 select-none cursor-pointer"
            >
              <div class="flex items-center gap-3 min-w-0">
                <div class="settings-icon-badge p-2 rounded-xl shrink-0">
                  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                    <circle cx="12" cy="12" r="10" />
                    <polyline points="12 6 12 12 16 14" />
                  </svg>
                </div>
                <div class="min-w-0">
                  <h2 class="text-sm sm:text-[15px] font-extrabold text-primary tracking-tight leading-tight">
                    Ring History
                  </h2>
                  <p class="text-xs text-secondary truncate mt-0.5">
                    {{ doorbell.ringEvents().length }} recent event(s) logged
                  </p>
                </div>
              </div>
              <svg
                width="16"
                height="16"
                class="transition-transform duration-300 shrink-0"
                [class.rotate-180]="isOpen('history')"
                [class.text-accent]="isOpen('history')"
                [class.text-secondary]="!isOpen('history')"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="2.5"
                aria-hidden="true"
              >
                <polyline points="6 9 12 15 18 9" />
              </svg>
            </button>

            @if (isOpen('history')) {
              <div class="px-3.5 pb-4 pt-3 sm:px-4 space-y-2.5 border-t border-[var(--border-subtle)]">
                @if (doorbell.ringEvents().length === 0) {
                  <p class="text-xs text-secondary italic p-3 bg-input rounded-xl">
                    No ring events recorded yet.
                  </p>
                } @else {
                  <div class="flex justify-end">
                    <button type="button" (click)="doorbell.clearRingHistory()" class="btn-danger-soft px-2.5 py-1 rounded-lg text-[11px] font-bold cursor-pointer">
                      Clear History
                    </button>
                  </div>
                  <div class="space-y-2">
                    @for (ev of doorbell.ringEvents(); track ev.id) {
                      <div class="settings-nested-row p-2.5 px-3 rounded-xl flex flex-wrap items-center justify-between gap-2 text-xs">
                        <div class="flex items-center gap-2">
                          <span
                            class="px-2 py-0.5 rounded-full text-[10px] font-bold uppercase border"
                            [class.status-pill-warning]="ev.source === 'doorbell'"
                            [class.status-pill-info]="ev.source === 'remote_test'"
                            [class.status-pill-danger]="!ev.acked"
                          >
                            {{ ev.source }}
                          </span>
                          <span class="font-mono text-primary">{{ formatTime(ev.timestamp) }}</span>
                        </div>
                        <span
                          class="px-2 py-0.5 rounded-full text-[10px] font-bold border"
                          [class.status-pill-info]="!!ev.suppressedReason"
                          [class.status-pill-success]="!ev.suppressedReason && ev.acked"
                          [class.status-pill-danger]="!ev.suppressedReason && !ev.acked"
                        >
                          @if (ev.suppressedReason) {
                            Suppressed ({{ ev.suppressedReason }})
                          } @else if (ev.acked) {
                            Struck
                          } @else {
                            No ACK ({{ ev.attempts }}x)
                          }
                        </span>
                      </div>
                    }
                  </div>
                }
              </div>
            }
          </div>

          <!-- Panel: Multi-File Firmware OTA -->
          <div class="bg-card settings-card rounded-xl overflow-hidden" [class.settings-card--open]="isOpen('ota')">
            <button
              type="button"
              (click)="togglePanel('ota')"
              [attr.aria-expanded]="isOpen('ota')"
              class="settings-accordion-trigger w-full px-3.5 py-3 sm:px-4 sm:py-3.5 text-left flex items-center justify-between gap-3 select-none cursor-pointer"
            >
              <div class="flex items-center gap-3 min-w-0">
                <div class="settings-icon-badge p-2 rounded-xl shrink-0">
                  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                    <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
                    <polyline points="17 8 12 3 7 8" />
                    <line x1="12" y1="3" x2="12" y2="15" />
                  </svg>
                </div>
                <div class="min-w-0">
                  <h2 class="text-sm sm:text-[15px] font-extrabold text-primary tracking-tight leading-tight">
                    Multi-File Firmware OTA
                  </h2>
                  <p class="text-xs text-secondary truncate mt-0.5 font-mono">
                    Striker v{{ ota.strikerCurrent()?.version ?? 0 }} &bull; Sensor v{{ ota.sensorCurrent()?.version ?? 0 }}
                  </p>
                </div>
              </div>
              <svg
                width="16"
                height="16"
                class="transition-transform duration-300 shrink-0"
                [class.rotate-180]="isOpen('ota')"
                [class.text-accent]="isOpen('ota')"
                [class.text-secondary]="!isOpen('ota')"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="2.5"
                aria-hidden="true"
              >
                <polyline points="6 9 12 15 18 9" />
              </svg>
            </button>

            @if (isOpen('ota')) {
              <div class="px-3.5 pb-4 pt-3 sm:px-4 space-y-3.5 border-t border-[var(--border-subtle)]">
                <p class="text-xs text-secondary">
                  Select one or more runtime modules (<code class="font-mono text-primary">main.py</code>,
                  <code class="font-mono text-primary">striker_node.py</code>,
                  <code class="font-mono text-primary">sensor_node.py</code>,
                  <code class="font-mono text-primary">cloud_sync.py</code>,
                  <code class="font-mono text-primary">ota_multi.py</code>). SHA-256 &amp; compile-verified with automatic boot-guard rollback.
                </p>

                @if (ota.errorMessage()) {
                  <div role="alert" class="settings-banner-danger p-3 rounded-xl text-xs font-medium">
                    {{ ota.errorMessage() }}
                  </div>
                }
                @if (ota.statusMessage()) {
                  <div class="settings-banner-success p-3 rounded-xl text-xs font-medium">
                    {{ ota.statusMessage() }}
                  </div>
                }

                <div class="flex flex-wrap items-center gap-2.5">
                  <select
                    [ngModel]="otaTarget()"
                    (ngModelChange)="otaTarget.set($event)"
                    class="settings-nested-input rounded-lg px-3 py-2 text-xs"
                  >
                    <option value="both">Both Nodes (Striker + Sensor)</option>
                    <option value="striker">Striker Node Only</option>
                    <option value="sensor">Sensor Node Only</option>
                  </select>

                  <label class="btn-metal px-3.5 py-2 rounded-lg text-xs font-bold cursor-pointer inline-flex items-center">
                    <span>Select .py Files</span>
                    <input type="file" accept=".py" multiple (change)="onOtaFilesSelected($event)" class="hidden" />
                  </label>

                  <button
                    type="button"
                    (click)="deployStagedOta()"
                    [disabled]="ota.uploading() || stagedOtaFiles().length === 0"
                    class="btn-brand-cta px-4 py-2 rounded-lg text-xs font-extrabold cursor-pointer disabled:opacity-50"
                  >
                    {{ ota.uploading() ? 'Uploading…' : 'Push OTA Bundle' }}
                  </button>
                </div>

                @if (stagedOtaFiles().length > 0) {
                  <div class="settings-nested-row rounded-xl p-3 space-y-1.5 text-xs">
                    <div class="font-bold text-accent">
                      Staged Bundle ({{ stagedOtaFiles().length }} file(s))
                    </div>
                    @for (f of stagedOtaFiles(); track f.filename) {
                      <div class="flex items-center justify-between font-mono text-[11px] text-primary">
                        <span>{{ f.filename }}</span>
                        <span class="text-secondary">{{ f.sizeBytes }} B &bull; {{ f.sha256.slice(0, 10) }}…</span>
                      </div>
                    }
                  </div>
                }
              </div>
            }
          </div>

          <!-- Panel: Node Provisioning & Tokens -->
          <div class="bg-card settings-card rounded-xl overflow-hidden" [class.settings-card--open]="isOpen('provisioning')">
            <button
              type="button"
              (click)="togglePanel('provisioning')"
              [attr.aria-expanded]="isOpen('provisioning')"
              class="settings-accordion-trigger w-full px-3.5 py-3 sm:px-4 sm:py-3.5 text-left flex items-center justify-between gap-3 select-none cursor-pointer"
            >
              <div class="flex items-center gap-3 min-w-0">
                <div class="settings-icon-badge p-2 rounded-xl shrink-0">
                  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                    <path d="M21 2l-2 2m-7.61 7.61a5.5 5.5 0 1 1-7.778 7.778 5.5 5.5 0 0 1 7.777-7.777zm0 0L15.5 7.5m0 0l3 3L22 7l-3-3m-3.5 3.5L19 4" />
                  </svg>
                </div>
                <div class="min-w-0">
                  <h2 class="text-sm sm:text-[15px] font-extrabold text-primary tracking-tight leading-tight">
                    Node Provisioning &amp; Captive Portal Tokens
                  </h2>
                  <p class="text-xs text-secondary truncate mt-0.5">
                    Copy <code class="font-mono">wifi.json</code> / <code class="font-mono">settings.json</code> or rotate device tokens
                  </p>
                </div>
              </div>
              <svg
                width="16"
                height="16"
                class="transition-transform duration-300 shrink-0"
                [class.rotate-180]="isOpen('provisioning')"
                [class.text-accent]="isOpen('provisioning')"
                [class.text-secondary]="!isOpen('provisioning')"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="2.5"
                aria-hidden="true"
              >
                <polyline points="6 9 12 15 18 9" />
              </svg>
            </button>

            @if (isOpen('provisioning') && doorbell.meta()) {
              <div class="px-3.5 pb-4 pt-3 sm:px-4 grid grid-cols-1 sm:grid-cols-2 gap-3 border-t border-[var(--border-subtle)]">
                @for (role of roles; track role) {
                  <div class="settings-nested-row rounded-xl p-3.5 space-y-3">
                    <div class="flex items-center justify-between">
                      <h3 class="text-xs font-extrabold uppercase tracking-wider text-primary">{{ role }} Node</h3>
                      <button type="button" (click)="doorbell.regenerateToken(role)" class="btn-danger-soft px-2 py-1 rounded-md text-[10px] font-bold cursor-pointer">
                        Rotate Token
                      </button>
                    </div>

                    <div>
                      <div class="flex items-center justify-between text-[11px] text-secondary mb-1">
                        <span class="font-mono">wifi.json</span>
                        <button type="button" (click)="copyText(doorbell.buildWifiJson(role), role + ' wifi.json')" class="text-accent font-bold hover:underline cursor-pointer">
                          Copy
                        </button>
                      </div>
                      <pre class="bg-input rounded-lg p-2.5 text-[10px] font-mono text-primary overflow-x-auto">{{ doorbell.buildWifiJson(role) }}</pre>
                    </div>

                    <div>
                      <div class="flex items-center justify-between text-[11px] text-secondary mb-1">
                        <span class="font-mono">settings.json</span>
                        <button type="button" (click)="copyText(doorbell.buildSettingsJson(role), role + ' settings.json')" class="text-accent font-bold hover:underline cursor-pointer">
                          Copy
                        </button>
                      </div>
                      <pre class="bg-input rounded-lg p-2.5 text-[10px] font-mono text-primary overflow-x-auto">{{ doorbell.buildSettingsJson(role) }}</pre>
                    </div>
                  </div>
                }
              </div>
            }
          </div>
        </section>
      </div>
    </main>
  `,
})
export class DashboardComponent {
  readonly Math = Math;
  readonly auth = inject(AuthService);
  readonly doorbell = inject(DoorbellService);
  readonly ota = inject(FirmwareOtaService);
  readonly theme = inject(ThemeService);

  readonly roles: readonly NodeRole[] = ['striker', 'sensor'];
  readonly timezonePresets = TIMEZONE_PRESETS;

  readonly draft = signal<DoorbellConfig>({ ...DEFAULT_DOORBELL_CONFIG });
  readonly openPanels = signal<Set<SettingsPanel>>(new Set(['nodes', 'chime']));
  readonly otaTarget = signal<NodeRole | 'both'>('both');
  readonly stagedOtaFiles = signal<StagedFirmwareFile[]>([]);

  readonly strikeSchedule = computed(() => computeStrikeSchedule(this.draft()));

  readonly totalChimeDurationMs = computed(() => {
    const pulses = this.strikeSchedule();
    const cfg = this.draft();
    let burstMs = 0;
    pulses.forEach((p, idx) => {
      burstMs += p.onMs;
      if (idx < pulses.length - 1) burstMs += p.offMs;
    });
    return burstMs * cfg.burstCount + Math.max(0, cfg.burstCount - 1) * cfg.burstPauseMs;
  });

  readonly nodeCards = computed(() => {
    const now = Date.now();
    const isOnline = (st: NodeStatus | null): boolean =>
      Boolean(st && st.updatedAt > 0 && now - st.updatedAt < 180_000);

    return [
      {
        role: 'striker' as NodeRole,
        title: 'Striker Node',
        subtitle: 'Antique Brass Bell Solenoid (GP16)',
        status: this.doorbell.strikerStatus(),
        online: isOnline(this.doorbell.strikerStatus()),
      },
      {
        role: 'sensor' as NodeRole,
        title: 'Sensor Node',
        subtitle: '24V AC Nest Doorbell Optocoupler (GP15)',
        status: this.doorbell.sensorStatus(),
        online: isOnline(this.doorbell.sensorStatus()),
      },
    ];
  });

  constructor() {
    effect(() => {
      this.draft.set({ ...this.doorbell.config() });
    });
  }

  isOpen(panel: SettingsPanel): boolean {
    return this.openPanels().has(panel);
  }

  togglePanel(panel: SettingsPanel): void {
    this.openPanels.update((cur) => {
      const next = new Set(cur);
      if (next.has(panel)) {
        next.delete(panel);
      } else {
        next.add(panel);
      }
      return next;
    });
  }

  patchDraft(partial: Partial<DoorbellConfig>): void {
    this.draft.update((cur) => ({ ...cur, ...partial }));
  }

  resetDraftFromLive(): void {
    this.draft.set({ ...this.doorbell.config() });
  }

  async toggleMuteQuick(): Promise<void> {
    const next = { ...this.draft(), muted: !this.draft().muted };
    this.draft.set(next);
    await this.doorbell.saveConfig(next);
  }

  async saveAllConfig(andTestStrike: boolean): Promise<void> {
    const ok = await this.doorbell.saveConfig(this.draft());
    if (ok && andTestStrike) {
      await this.doorbell.sendCommand('striker', 'test_ring');
    }
  }

  formatTimeInput(h: number, m: number): string {
    return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}`;
  }

  setQuietTime(which: 'start' | 'end', value: string): void {
    const [hStr, mStr] = String(value || '').split(':');
    const h = Math.max(0, Math.min(23, Number(hStr ?? 0)));
    const m = Math.max(0, Math.min(59, Number(mStr ?? 0)));
    if (which === 'start') {
      this.patchDraft({ quietStartHour: h, quietStartMinute: m });
    } else {
      this.patchDraft({ quietEndHour: h, quietEndMinute: m });
    }
  }

  formatTime(epochMs: number): string {
    if (!epochMs) return 'Not synced';
    return new Date(epochMs).toLocaleString();
  }

  formatShortTime(epochMs: number): string {
    if (!epochMs) return '—';
    return new Date(epochMs).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  }

  formatUptime(sec: number): string {
    if (!sec) return '0m';
    const d = Math.floor(sec / 86400);
    const h = Math.floor((sec % 86400) / 3600);
    const m = Math.floor((sec % 3600) / 60);
    if (d > 0) return `${d}d ${h}h`;
    if (h > 0) return `${h}h ${m}m`;
    return `${m}m`;
  }

  async onOtaFilesSelected(event: Event): Promise<void> {
    const input = event.target as HTMLInputElement;
    if (!input.files || input.files.length === 0) return;
    try {
      const staged = await this.ota.stageFiles(input.files);
      this.stagedOtaFiles.set(staged);
    } catch (err) {
      this.ota.errorMessage.set(err instanceof Error ? err.message : 'Invalid file selection');
    } finally {
      input.value = '';
    }
  }

  async deployStagedOta(): Promise<void> {
    const files = this.stagedOtaFiles();
    if (files.length === 0) return;
    await this.ota.uploadBundle(this.otaTarget(), files);
    if (!this.ota.errorMessage()) {
      this.stagedOtaFiles.set([]);
    }
  }

  async copyText(text: string, label: string): Promise<void> {
    try {
      await navigator.clipboard.writeText(text);
      this.doorbell.notice.set(`Copied ${label} to clipboard.`);
    } catch {
      this.doorbell.error.set('Clipboard copy failed.');
    }
  }
}
