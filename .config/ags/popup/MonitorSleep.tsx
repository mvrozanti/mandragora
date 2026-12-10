import { Gtk } from "ags/gtk4"
import { createState, With } from "ags"
import Popup from "../widget/Popup"
import { Icon } from "../widget/parts"
import { json, spawn } from "../lib/run"
import { closeCurrent } from "../lib/popups"

type Status = { armed: boolean; remaining: number }

const PRESETS = [
  { label: "Now", icon: "power_settings_new", min: 0 },
  { label: "30 min", icon: "schedule", min: 30 },
  { label: "1 h", icon: "schedule", min: 60 },
  { label: "2 h", icon: "schedule", min: 120, primary: true },
  { label: "3 h", icon: "schedule", min: 180 },
  { label: "4 h", icon: "schedule", min: 240 },
]

function short(sec: number): string {
  if (sec < 60) return `${sec}s`
  const m = Math.floor(sec / 60)
  if (m < 60) return `${m} min`
  const h = Math.floor(m / 60)
  const mm = m % 60
  return mm ? `${h} h ${mm} min` : `${h} h`
}

export default function MonitorSleepPopup() {
  const [st, setSt] = createState<Status>({ armed: false, remaining: 0 })
  const load = () =>
    json<Status>(["monitor-sleep", "status"])
      .then(setSt)
      .catch(() => setSt({ armed: false, remaining: 0 }))

  const arm = (min: number) => {
    closeCurrent()
    spawn(min === 0 ? ["monitor-sleep", "now"] : ["monitor-sleep", "arm", String(min)], 150)
  }
  const cancel = () => {
    closeCurrent()
    spawn(["monitor-sleep", "cancel"], 150)
  }

  return (
    <Popup
      name="monitor-sleep"
      width={400}
      icon="bedtime"
      title="Monitor sleep"
      subtitle={st((s) => (s.armed ? `Turns off in ${short(s.remaining)}` : "Blank the screen after a delay"))}
      onOpen={load}
    >
      <box orientation={Gtk.Orientation.VERTICAL}>
        <With value={st((s) => s.armed)}>
          {(armed: boolean) =>
            armed && (
              <box class="lock-banner" spacing={12}>
                <Icon name="bedtime" class="filled" />
                <box orientation={Gtk.Orientation.VERTICAL} hexpand valign={Gtk.Align.CENTER}>
                  <label class="lock-title" xalign={0} label={st((s) => `Turns off in ${short(s.remaining)}`)} />
                  <label class="subtitle" xalign={0} label="Monitor will go to standby" />
                </box>
                <button class="button" onClicked={cancel}>
                  <label label="Cancel" />
                </button>
              </box>
            )
          }
        </With>

        <box class="power-grid" spacing={8} homogeneous>
          {PRESETS.map((p) => (
            <button
              class={p.primary ? "power-tile primary" : "power-tile"}
              onClicked={() => arm(p.min)}
            >
              <box orientation={Gtk.Orientation.VERTICAL} valign={Gtk.Align.CENTER} spacing={4}>
                <Icon name={p.icon} class="tile-icon" />
                <label class="tile-label" label={p.label} />
              </box>
            </button>
          ))}
        </box>
      </box>
    </Popup>
  )
}
