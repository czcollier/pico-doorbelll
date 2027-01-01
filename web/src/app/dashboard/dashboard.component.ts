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

@Component({
  selector: 'db-dashboard',
  imports: [CommonModule, FormsModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="max-w-5xl mx-auto px-4 py-6 sm:px-6 pb-20 space-y-6">
      <!-- Top Header -->
      <header class="flex flex-wrap items-center justify-between gap-4">
        <div class="flex items-center gap-3">
          <div
            class="h-11 w-11 rounded-xl flex items-center justify-center border border-amber-400/30 bg-amber-500/10 shrink-0"
          >
            <svg
              width="22"
              height="22"
              viewBox="0 0 24 24"
              fill="none"
              stroke="#ecc06c"
              stroke-width="2"
              stroke-linecap="round"
              stroke-linejoin="round"
              aria-hidden="true"
            >
              <path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"></path>
              <path d="M13.73 21a2 2 0 0 1-3.46 0"></path>
            </svg>
          </div>
          <div>
            <h1 class="text-xl sm:text-2xl font-black tracking-tight text-[#f5f0e6]">
              Pico Doorbell Console
            </h1>
            <p class="text-xs text-[#a89f91]">
              Signed in as <span class="font-mono text-[#f5f0e6]">{{ auth.user()?.email }}</span>
            </p>
          </div>
        </div>

        <div class="flex items-center gap-2.5 flex-wrap">
          <button
            type="button"
            (click)="toggleMuteQuick()"
            [disabled]="doorbell.saving()"
            class="rounded-xl px-3.5 py-2 text-xs font-bold border transition-colors cursor-pointer"
            [class.bg-red-500/15]="draft().muted"
            [class.border-red-400/40]="draft().muted"
            [class.text-red-200]="draft().muted"
            [class.bg-emerald-500/10]="!draft().muted"
            [class.border-emerald-400/30]="!draft().muted"
            [class.text-emerald-200]="!draft().muted"
          >
            {{ draft().muted ? 'Bell Muted' : 'Bell Active' }}
          </button>

          <button
            type="button"
            (click)="doorbell.sendCommand('striker', 'test_ring')"
            [disabled]="doorbell.commandPending() !== null"
            class="btn-brass rounded-xl px-4 py-2 text-xs cursor-pointer disabled:opacity-50"
          >
            Test Ring
          </button>

          <button
            type="button"
            (click)="auth.logout()"
            class="btn-metal rounded-xl px-3.5 py-2 text-xs font-bold cursor-pointer"
          >
            Sign Out
          </button>
        </div>
      </header>

      <!-- Feedback Banners -->
      @if (doorbell.error()) {
        <div
          role="alert"
          class="rounded-xl border border-red-500/40 bg-red-500/10 px-4 py-3 text-xs text-red-200"
        >
          {{ doorbell.error() }}
        </div>
      }
      @if (doorbell.notice()) {
        <div
          class="rounded-xl border border-amber-400/35 bg-amber-500/10 px-4 py-3 text-xs text-amber-100"
        >
          {{ doorbell.notice() }}
        </div>
      }

      <!-- Node Health Cards -->
      <section class="grid grid-cols-1 md:grid-cols-2 gap-4">
        @for (node of nodeCards(); track node.role) {
          <div class="console-card rounded-2xl p-5 flex flex-col justify-between gap-4">
            <div class="flex items-start justify-between gap-3">
              <div>
                <div class="flex items-center gap-2">
                  <h2 class="text-base font-extrabold text-[#f5f0e6]">{{ node.title }}</h2>
                  <span
                    class="px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider rounded-full border"
                    [class.bg-emerald-500/15]="node.online"
                    [class.border-emerald-400/40]="node.online"
                    [class.text-emerald-200]="node.online"
                    [class.bg-zinc-800]="!node.online"
                    [class.border-zinc-700]="!node.online"
                    [class.text-zinc-400]="!node.online"
                  >
                    {{ node.online ? 'Online' : 'Offline' }}
                  </span>
                  @if (node.status?.quietActive) {
                    <span
                      class="px-2 py-0.5 text-[10px] font-bold uppercase rounded-full border border-indigo-400/40 bg-indigo-500/15 text-indigo-200"
                    >
                      Quiet Hours
                    </span>
                  }
                </div>
                <p class="text-xs text-[#a89f91] mt-0.5">{{ node.subtitle }}</p>
              </div>
              <span class="font-mono text-[11px] text-amber-300/90 bg-amber-500/10 px-2 py-1 rounded-lg border border-amber-400/20">
                FW v{{ node.status?.firmwareVersion ?? 0 }}
              </span>
            </div>

            @if (node.status; as st) {
              <dl class="grid grid-cols-2 gap-x-4 gap-y-2 text-xs">
                <div>
                  <dt class="text-[#a89f91]">LAN IP</dt>
                  <dd class="font-mono text-[#f5f0e6]">{{ st.ip || '—' }}</dd>
                </div>
                <div>
                  <dt class="text-[#a89f91]">Wi-Fi / RSSI</dt>
                  <dd class="font-mono text-[#f5f0e6]">
                    {{ st.ssid || '—' }} ({{ st.rssi }} dBm)
                  </dd>
                </div>
                <div>
                  <dt class="text-[#a89f91]">Uptime / Rings</dt>
                  <dd class="font-mono text-[#f5f0e6]">
                    {{ formatUptime(st.uptimeSec) }} &bull; {{ st.ringCount }}
                  </dd>
                </div>
                <div>
                  <dt class="text-[#a89f91]">Last Heartbeat</dt>
                  <dd class="font-mono text-[#f5f0e6]">{{ formatTime(st.updatedAt) }}</dd>
                </div>
              </dl>
            } @else {
              <p class="text-xs text-[#a89f91] italic">
                Waiting for first heartbeat from this node. Flash firmware &amp; add its device
                token via Provisioning below.
              </p>
            }

            <div class="flex flex-wrap gap-2 pt-2 border-t border-white/5">
              <button
                type="button"
                (click)="doorbell.sendCommand(node.role, 'test_ring')"
                [disabled]="doorbell.commandPending() !== null"
                class="btn-metal rounded-lg px-3 py-1.5 text-xs font-semibold cursor-pointer disabled:opacity-50"
              >
                {{ node.role === 'striker' ? 'Strike Test' : 'Send UDP Test' }}
              </button>
              <button
                type="button"
                (click)="doorbell.sendCommand(node.role, 'start_portal')"
                [disabled]="doorbell.commandPending() !== null"
                class="btn-metal rounded-lg px-3 py-1.5 text-xs font-semibold cursor-pointer disabled:opacity-50"
              >
                Wi-Fi Portal
              </button>
              <button
                type="button"
                (click)="doorbell.sendCommand(node.role, 'reboot')"
                [disabled]="doorbell.commandPending() !== null"
                class="btn-metal rounded-lg px-3 py-1.5 text-xs font-semibold cursor-pointer disabled:opacity-50"
              >
                Reboot
              </button>
            </div>
          </div>
        }
      </section>

      <!-- Antique Rotary Chime Tuner -->
      <section class="console-card rounded-2xl p-5 sm:p-6 space-y-5">
        <div class="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 class="text-base font-extrabold text-[#f5f0e6]">
              Antique Rotary Chime Tuner
            </h2>
            <p class="text-xs text-[#a89f91] mt-0.5">
              Tune solenoid pulse duration and handle spin-up acceleration live without reflashing.
            </p>
          </div>
          <span class="font-mono text-xs text-amber-200 bg-amber-500/10 border border-amber-400/25 rounded-lg px-2.5 py-1">
            Total chime: ~{{ totalChimeDurationMs() }} ms
          </span>
        </div>

        <!-- Live Strike Cadence Bar Visualizer -->
        <div class="console-card-elevated rounded-xl p-3.5 space-y-2">
          <div class="flex items-center justify-between text-[11px] text-[#a89f91]">
            <span>Single Burst Cadence ({{ strikeSchedule().length }} strikes &times; {{ draft().burstCount }} bursts)</span>
            <span class="font-mono">
              {{ strikeSchedule()[0]?.offMs }}ms &rarr; {{ strikeSchedule()[strikeSchedule().length - 1]?.offMs }}ms gap
            </span>
          </div>
          <div class="flex items-center gap-1 overflow-x-auto py-1">
            @for (pulse of strikeSchedule(); track pulse.index; let last = $last) {
              <div class="flex items-center gap-1 shrink-0">
                <div
                  class="h-7 rounded-md flex items-center justify-center text-[10px] font-mono font-bold text-[#141009] px-1.5"
                  [class.bg-amber-400]="pulse.phase === 'spin-up'"
                  [class.bg-amber-200]="pulse.phase === 'spin-down'"
                  [style.min-width.px]="Math.max(24, pulse.onMs * 0.6)"
                  [title]="'Strike #' + pulse.index + ': ' + pulse.onMs + ' ms ON'"
                >
                  {{ pulse.onMs }}
                </div>
                @if (!last) {
                  <div
                    class="h-2 rounded-full bg-white/15 flex items-center justify-center"
                    [style.width.px]="Math.max(12, pulse.offMs * 0.45)"
                    [title]="'Gap: ' + pulse.offMs + ' ms OFF'"
                  ></div>
                }
              </div>
            }
          </div>
        </div>

        <!-- Sliders Grid -->
        <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          <label class="block space-y-1.5">
            <div class="flex justify-between text-xs">
              <span class="text-[#a89f91]">Pulse ON (Solenoid)</span>
              <span class="font-mono text-[#f5f0e6]">{{ draft().pulseOnMs }} ms</span>
            </div>
            <input
              type="range"
              min="10"
              max="100"
              step="5"
              [ngModel]="draft().pulseOnMs"
              (ngModelChange)="patchDraft({ pulseOnMs: +$event })"
              class="w-full"
            />
          </label>

          <label class="block space-y-1.5">
            <div class="flex justify-between text-xs">
              <span class="text-[#a89f91]">Initial Strike Gap</span>
              <span class="font-mono text-[#f5f0e6]">{{ draft().strikeDelayMs }} ms</span>
            </div>
            <input
              type="range"
              min="25"
              max="250"
              step="5"
              [ngModel]="draft().strikeDelayMs"
              (ngModelChange)="patchDraft({ strikeDelayMs: +$event })"
              class="w-full"
            />
          </label>

          <label class="block space-y-1.5">
            <div class="flex justify-between text-xs">
              <span class="text-[#a89f91]">Spin-Up Decrement / Strike</span>
              <span class="font-mono text-[#f5f0e6]">-{{ draft().strikeDecMs }} ms</span>
            </div>
            <input
              type="range"
              min="0"
              max="40"
              step="2"
              [ngModel]="draft().strikeDecMs"
              (ngModelChange)="patchDraft({ strikeDecMs: +$event })"
              class="w-full"
            />
          </label>

          <label class="block space-y-1.5">
            <div class="flex justify-between text-xs">
              <span class="text-[#a89f91]">Min Gap Floor</span>
              <span class="font-mono text-[#f5f0e6]">{{ draft().minStrikeDelayMs }} ms</span>
            </div>
            <input
              type="range"
              min="15"
              max="120"
              step="5"
              [ngModel]="draft().minStrikeDelayMs"
              (ngModelChange)="patchDraft({ minStrikeDelayMs: +$event })"
              class="w-full"
            />
          </label>

          <label class="block space-y-1.5">
            <div class="flex justify-between text-xs">
              <span class="text-[#a89f91]">Strikes / Burst</span>
              <span class="font-mono text-[#f5f0e6]">{{ draft().strikesPerBurst }}</span>
            </div>
            <input
              type="range"
              min="1"
              max="12"
              step="1"
              [ngModel]="draft().strikesPerBurst"
              (ngModelChange)="patchDraft({ strikesPerBurst: +$event })"
              class="w-full"
            />
          </label>

          <label class="block space-y-1.5">
            <div class="flex justify-between text-xs">
              <span class="text-[#a89f91]">Bursts / Ring</span>
              <span class="font-mono text-[#f5f0e6]">{{ draft().burstCount }}</span>
            </div>
            <input
              type="range"
              min="1"
              max="4"
              step="1"
              [ngModel]="draft().burstCount"
              (ngModelChange)="patchDraft({ burstCount: +$event })"
              class="w-full"
            />
          </label>

          <label class="block space-y-1.5">
            <div class="flex justify-between text-xs">
              <span class="text-[#a89f91]">Pause Between Bursts</span>
              <span class="font-mono text-[#f5f0e6]">{{ draft().burstPauseMs }} ms</span>
            </div>
            <input
              type="range"
              min="150"
              max="1500"
              step="50"
              [ngModel]="draft().burstPauseMs"
              (ngModelChange)="patchDraft({ burstPauseMs: +$event })"
              class="w-full"
            />
          </label>

          <label class="block space-y-1.5">
            <div class="flex justify-between text-xs">
              <span class="text-[#a89f91]">Spin-Down Coast Strikes</span>
              <span class="font-mono text-[#f5f0e6]">{{ draft().spinDownStrikes }}</span>
            </div>
            <input
              type="range"
              min="0"
              max="4"
              step="1"
              [ngModel]="draft().spinDownStrikes"
              (ngModelChange)="patchDraft({ spinDownStrikes: +$event })"
              class="w-full"
            />
          </label>

          <label class="block space-y-1.5">
            <div class="flex justify-between text-xs">
              <span class="text-[#a89f91]">Spin-Down Slowdown / Strike</span>
              <span class="font-mono text-[#f5f0e6]">+{{ draft().spinDownIncMs }} ms</span>
            </div>
            <input
              type="range"
              min="5"
              max="60"
              step="5"
              [ngModel]="draft().spinDownIncMs"
              (ngModelChange)="patchDraft({ spinDownIncMs: +$event })"
              class="w-full"
            />
          </label>
        </div>

        <div class="flex flex-wrap items-center justify-end gap-2.5 pt-2 border-t border-white/5">
          <button
            type="button"
            (click)="resetDraftFromLive()"
            class="btn-metal rounded-xl px-4 py-2 text-xs font-semibold cursor-pointer"
          >
            Discard Changes
          </button>
          <button
            type="button"
            (click)="saveAllConfig(false)"
            [disabled]="doorbell.saving()"
            class="btn-metal rounded-xl px-4 py-2 text-xs font-bold cursor-pointer disabled:opacity-50"
          >
            Save Config
          </button>
          <button
            type="button"
            (click)="saveAllConfig(true)"
            [disabled]="doorbell.saving()"
            class="btn-brass rounded-xl px-4 py-2 text-xs cursor-pointer disabled:opacity-50"
          >
            Save &amp; Test Strike
          </button>
        </div>
      </section>

      <!-- Quiet Hours + Sensor / LAN UDP Settings -->
      <section class="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <!-- Quiet Hours -->
        <div class="console-card rounded-2xl p-5 space-y-4">
          <div class="flex items-center justify-between gap-2">
            <div>
              <h2 class="text-base font-extrabold text-[#f5f0e6]">Quiet Hours</h2>
              <p class="text-xs text-[#a89f91]">
                Suppress physical strikes overnight while still logging ring history.
              </p>
            </div>
            <label class="inline-flex items-center gap-2 text-xs font-semibold cursor-pointer">
              <input
                type="checkbox"
                [ngModel]="draft().quietHoursEnabled"
                (ngModelChange)="patchDraft({ quietHoursEnabled: !!$event })"
                class="h-4 w-4 accent-amber-400"
              />
              <span>Enabled</span>
            </label>
          </div>

          <div class="grid grid-cols-2 gap-3">
            <label class="block text-xs space-y-1">
              <span class="text-[#a89f91]">Start (Local)</span>
              <input
                type="time"
                [ngModel]="formatTimeInput(draft().quietStartHour, draft().quietStartMinute)"
                (ngModelChange)="setQuietTime('start', $event)"
                class="w-full rounded-xl bg-[#211e19] border border-white/10 px-3 py-2 font-mono text-sm text-[#f5f0e6]"
              />
            </label>
            <label class="block text-xs space-y-1">
              <span class="text-[#a89f91]">End (Local)</span>
              <input
                type="time"
                [ngModel]="formatTimeInput(draft().quietEndHour, draft().quietEndMinute)"
                (ngModelChange)="setQuietTime('end', $event)"
                class="w-full rounded-xl bg-[#211e19] border border-white/10 px-3 py-2 font-mono text-sm text-[#f5f0e6]"
              />
            </label>
          </div>

          <label class="block text-xs space-y-1">
            <span class="text-[#a89f91]">Timezone Offset</span>
            <select
              [ngModel]="draft().utcOffsetMin"
              (ngModelChange)="patchDraft({ utcOffsetMin: +$event })"
              class="w-full rounded-xl bg-[#211e19] border border-white/10 px-3 py-2 text-xs text-[#f5f0e6]"
            >
              @for (tz of timezonePresets; track tz.label) {
                <option [ngValue]="tz.offsetMin">{{ tz.label }}</option>
              }
            </select>
          </label>
        </div>

        <!-- Sensor & Local UDP -->
        <div class="console-card rounded-2xl p-5 space-y-4">
          <div class="flex items-center justify-between gap-2">
            <div>
              <h2 class="text-base font-extrabold text-[#f5f0e6]">Sensor &amp; LAN UDP</h2>
              <p class="text-xs text-[#a89f91]">
                Direct local LAN trigger path (&lt; 500 ms, works offline).
              </p>
            </div>
            @if (doorbell.strikerStatus()?.ip; as liveIp) {
              @if (liveIp !== draft().strikerIp) {
                <button
                  type="button"
                  (click)="patchDraft({ strikerIp: liveIp })"
                  class="btn-metal rounded-lg px-2.5 py-1 text-[11px] font-semibold cursor-pointer"
                >
                  Use {{ liveIp }}
                </button>
              }
            }
          </div>

          <div class="grid grid-cols-2 gap-3">
            <label class="block text-xs space-y-1 col-span-2 sm:col-span-1">
              <span class="text-[#a89f91]">Striker LAN IP</span>
              <input
                type="text"
                [ngModel]="draft().strikerIp"
                (ngModelChange)="patchDraft({ strikerIp: $event })"
                class="w-full rounded-xl bg-[#211e19] border border-white/10 px-3 py-2 font-mono text-xs text-[#f5f0e6]"
              />
            </label>
            <label class="block text-xs space-y-1 col-span-2 sm:col-span-1">
              <span class="text-[#a89f91]">UDP Port</span>
              <input
                type="number"
                min="1024"
                max="65535"
                [ngModel]="draft().udpPort"
                (ngModelChange)="patchDraft({ udpPort: +$event })"
                class="w-full rounded-xl bg-[#211e19] border border-white/10 px-3 py-2 font-mono text-xs text-[#f5f0e6]"
              />
            </label>
            <label class="block text-xs space-y-1">
              <span class="text-[#a89f91]">UDP Retries</span>
              <input
                type="number"
                min="1"
                max="15"
                [ngModel]="draft().udpRetries"
                (ngModelChange)="patchDraft({ udpRetries: +$event })"
                class="w-full rounded-xl bg-[#211e19] border border-white/10 px-3 py-2 font-mono text-xs text-[#f5f0e6]"
              />
            </label>
            <label class="block text-xs space-y-1">
              <span class="text-[#a89f91]">ACK Timeout (ms)</span>
              <input
                type="number"
                min="20"
                max="500"
                [ngModel]="draft().udpAckTimeoutMs"
                (ngModelChange)="patchDraft({ udpAckTimeoutMs: +$event })"
                class="w-full rounded-xl bg-[#211e19] border border-white/10 px-3 py-2 font-mono text-xs text-[#f5f0e6]"
              />
            </label>
            <label class="block text-xs space-y-1">
              <span class="text-[#a89f91]">AC Zero-Cross Reset (ms)</span>
              <input
                type="number"
                min="100"
                max="5000"
                [ngModel]="draft().ringResetMs"
                (ngModelChange)="patchDraft({ ringResetMs: +$event })"
                class="w-full rounded-xl bg-[#211e19] border border-white/10 px-3 py-2 font-mono text-xs text-[#f5f0e6]"
              />
            </label>
            <label class="flex items-center gap-2 text-xs pt-5 cursor-pointer">
              <input
                type="checkbox"
                [ngModel]="draft().startupTestRing"
                (ngModelChange)="patchDraft({ startupTestRing: !!$event })"
                class="h-4 w-4 accent-amber-400"
              />
              <span class="text-[#a89f91]">Ring once on sensor boot</span>
            </label>
          </div>
        </div>
      </section>

      <!-- Ring History -->
      <section class="console-card rounded-2xl p-5 space-y-4">
        <div class="flex items-center justify-between gap-2">
          <div>
            <h2 class="text-base font-extrabold text-[#f5f0e6]">Ring History</h2>
            <p class="text-xs text-[#a89f91]">
              Most recent doorbell presses, remote tests, and quiet-hours suppressions.
            </p>
          </div>
          @if (doorbell.ringEvents().length > 0) {
            <button
              type="button"
              (click)="doorbell.clearRingHistory()"
              class="btn-metal rounded-lg px-3 py-1.5 text-xs font-semibold cursor-pointer"
            >
              Clear History
            </button>
          }
        </div>

        @if (doorbell.ringEvents().length === 0) {
          <p class="text-xs text-[#a89f91] italic py-2">No ring events logged yet.</p>
        } @else {
          <div class="divide-y divide-white/5">
            @for (ev of doorbell.ringEvents(); track ev.id) {
              <div class="py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs">
                <div class="flex items-center gap-2.5">
                  <span
                    class="px-2 py-0.5 rounded-full text-[10px] font-bold uppercase border"
                    [class.bg-amber-500/15]="ev.source === 'doorbell'"
                    [class.border-amber-400/35]="ev.source === 'doorbell'"
                    [class.text-amber-200]="ev.source === 'doorbell'"
                    [class.bg-sky-500/15]="ev.source === 'remote_test'"
                    [class.border-sky-400/35]="ev.source === 'remote_test'"
                    [class.text-sky-200]="ev.source === 'remote_test'"
                    [class.bg-red-500/15]="!ev.acked"
                    [class.border-red-400/35]="!ev.acked"
                    [class.text-red-200]="!ev.acked"
                  >
                    {{ ev.source }}
                  </span>
                  <span class="font-mono text-[#f5f0e6]">{{ formatTime(ev.timestamp) }}</span>
                </div>
                <div class="flex items-center gap-2 text-[11px] text-[#a89f91]">
                  @if (ev.suppressedReason) {
                    <span class="text-indigo-300 font-semibold">
                      Suppressed ({{ ev.suppressedReason }})
                    </span>
                  } @else if (ev.acked) {
                    <span class="text-emerald-300 font-semibold">Struck</span>
                  } @else {
                    <span class="text-red-300 font-semibold">
                      No ACK ({{ ev.attempts }} attempts)
                    </span>
                  }
                </div>
              </div>
            }
          </div>
        }
      </section>

      <!-- Multi-File Firmware OTA -->
      <section class="console-card rounded-2xl p-5 space-y-4">
        <div class="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 class="text-base font-extrabold text-[#f5f0e6]">Multi-File Firmware OTA</h2>
            <p class="text-xs text-[#a89f91]">
              Upload one or more MicroPython modules (<code class="font-mono">main.py</code>,
              <code class="font-mono">striker_node.py</code>,
              <code class="font-mono">sensor_node.py</code>,
              <code class="font-mono">cloud_sync.py</code>,
              <code class="font-mono">ota_multi.py</code>). Verified by SHA-256 &amp; compile check
              with automatic boot-guard rollback.
            </p>
          </div>
          <div class="text-right font-mono text-[11px] text-[#a89f91] space-y-0.5">
            <div>
              Striker OTA:
              <span class="text-[#f5f0e6]">
                v{{ ota.strikerCurrent()?.version ?? 0 }}
                ({{ ota.strikerCurrent()?.files?.length ?? 0 }} files)
              </span>
            </div>
            <div>
              Sensor OTA:
              <span class="text-[#f5f0e6]">
                v{{ ota.sensorCurrent()?.version ?? 0 }}
                ({{ ota.sensorCurrent()?.files?.length ?? 0 }} files)
              </span>
            </div>
          </div>
        </div>

        @if (ota.errorMessage()) {
          <div
            role="alert"
            class="rounded-xl border border-red-500/40 bg-red-500/10 px-3.5 py-2.5 text-xs text-red-200"
          >
            {{ ota.errorMessage() }}
          </div>
        }
        @if (ota.statusMessage()) {
          <div
            class="rounded-xl border border-emerald-500/35 bg-emerald-500/10 px-3.5 py-2.5 text-xs text-emerald-200"
          >
            {{ ota.statusMessage() }}
          </div>
        }

        <div class="flex flex-wrap items-center gap-3">
          <select
            [ngModel]="otaTarget()"
            (ngModelChange)="otaTarget.set($event)"
            class="rounded-xl bg-[#211e19] border border-white/10 px-3 py-2 text-xs text-[#f5f0e6]"
          >
            <option value="both">Both Nodes (Striker + Sensor)</option>
            <option value="striker">Striker Node Only</option>
            <option value="sensor">Sensor Node Only</option>
          </select>

          <label
            class="btn-metal rounded-xl px-4 py-2 text-xs font-bold cursor-pointer inline-flex items-center gap-2"
          >
            <span>Select .py Files</span>
            <input
              type="file"
              accept=".py"
              multiple
              (change)="onOtaFilesSelected($event)"
              class="hidden"
            />
          </label>

          <button
            type="button"
            (click)="deployStagedOta()"
            [disabled]="ota.uploading() || stagedOtaFiles().length === 0"
            class="btn-brass rounded-xl px-4 py-2 text-xs cursor-pointer disabled:opacity-50"
          >
            {{ ota.uploading() ? 'Uploading…' : 'Push OTA Bundle' }}
          </button>
        </div>

        @if (stagedOtaFiles().length > 0) {
          <div class="console-card-elevated rounded-xl p-3 space-y-1.5 text-xs">
            <div class="font-bold text-amber-200">
              Staged Bundle ({{ stagedOtaFiles().length }} file(s))
            </div>
            @for (f of stagedOtaFiles(); track f.filename) {
              <div class="flex items-center justify-between font-mono text-[11px] text-[#f5f0e6]">
                <span>{{ f.filename }}</span>
                <span class="text-[#a89f91]">
                  {{ f.sizeBytes }} B &bull; {{ f.sha256.slice(0, 10) }}…
                </span>
              </div>
            }
          </div>
        }
      </section>

      <!-- Collapsible Node Provisioning / wifi.json Helper -->
      <section class="console-card rounded-2xl overflow-hidden">
        <button
          type="button"
          (click)="showProvisioning.set(!showProvisioning())"
          class="w-full px-5 py-4 flex items-center justify-between text-left cursor-pointer"
        >
          <div>
            <h2 class="text-sm font-extrabold text-[#f5f0e6]">
              Node Provisioning &amp; Captive Portal Tokens
            </h2>
            <p class="text-xs text-[#a89f91]">
              View or rotate device tokens and copy <code class="font-mono">wifi.json</code> /
              <code class="font-mono">settings.json</code> for each Pico W.
            </p>
          </div>
          <span class="text-xs font-bold text-amber-300">
            {{ showProvisioning() ? 'Hide' : 'Show' }}
          </span>
        </button>

        @if (showProvisioning() && doorbell.meta()) {
          <div class="px-5 pb-5 pt-2 border-t border-white/5 grid grid-cols-1 md:grid-cols-2 gap-4">
            @for (role of roles; track role) {
              <div class="console-card-elevated rounded-xl p-4 space-y-3">
                <div class="flex items-center justify-between">
                  <h3 class="text-sm font-bold capitalize text-[#f5f0e6]">{{ role }} Node</h3>
                  <button
                    type="button"
                    (click)="doorbell.regenerateToken(role)"
                    class="btn-metal rounded-lg px-2.5 py-1 text-[11px] font-semibold cursor-pointer"
                  >
                    Rotate Token
                  </button>
                </div>

                <div>
                  <div class="flex items-center justify-between text-[11px] text-[#a89f91] mb-1">
                    <span>wifi.json</span>
                    <button
                      type="button"
                      (click)="copyText(doorbell.buildWifiJson(role), role + ' wifi.json')"
                      class="text-amber-300 hover:underline cursor-pointer"
                    >
                      Copy
                    </button>
                  </div>
                  <pre
                    class="rounded-lg bg-black/40 p-2.5 text-[10px] font-mono text-[#e7e0d2] overflow-x-auto"
                  >{{ doorbell.buildWifiJson(role) }}</pre>
                </div>

                <div>
                  <div class="flex items-center justify-between text-[11px] text-[#a89f91] mb-1">
                    <span>settings.json</span>
                    <button
                      type="button"
                      (click)="copyText(doorbell.buildSettingsJson(role), role + ' settings.json')"
                      class="text-amber-300 hover:underline cursor-pointer"
                    >
                      Copy
                    </button>
                  </div>
                  <pre
                    class="rounded-lg bg-black/40 p-2.5 text-[10px] font-mono text-[#e7e0d2] overflow-x-auto"
                  >{{ doorbell.buildSettingsJson(role) }}</pre>
                </div>
              </div>
            }
          </div>
        }
      </section>
    </div>
  `,
})
export class DashboardComponent {
  readonly Math = Math;
  readonly auth = inject(AuthService);
  readonly doorbell = inject(DoorbellService);
  readonly ota = inject(FirmwareOtaService);

  readonly roles: readonly NodeRole[] = ['striker', 'sensor'];
  readonly timezonePresets = TIMEZONE_PRESETS;

  readonly draft = signal<DoorbellConfig>({ ...DEFAULT_DOORBELL_CONFIG });
  readonly showProvisioning = signal(false);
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
