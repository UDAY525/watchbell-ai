import { Link } from "react-router-dom";
import { Bell, Mail, MessageSquare, Send, Smartphone } from "lucide-react";
import type { ChannelAvailability } from "../lib/schemas";

export interface NotifySelection {
  in_app: boolean;
  email: boolean;
  sms: boolean;
  push: boolean;
  telegram: boolean;
}

export function NotifyChannelSelector({
  value,
  availability,
  onChange,
}: {
  value: NotifySelection;
  availability: ChannelAvailability;
  onChange: (next: NotifySelection) => void;
}) {
  const options: {
    key: keyof NotifySelection;
    label: string;
    available: boolean;
    hint: string | null | undefined;
    icon: typeof Mail;
  }[] = [
    {
      key: "in_app",
      label: "In-App",
      available: true,
      hint: null,
      icon: Bell,
    },
    {
      key: "push",
      label: "Web Push",
      available: availability.push,
      hint: availability.push_reason,
      icon: Smartphone,
    },
    {
      key: "email",
      label: "Email",
      available: availability.email,
      hint: availability.email_reason,
      icon: Mail,
    },
    {
      key: "sms",
      label: "SMS / Phone",
      available: availability.sms,
      hint: availability.sms_reason,
      icon: MessageSquare,
    },
    {
      key: "telegram",
      label: "Telegram",
      available: availability.telegram,
      hint: availability.telegram_reason,
      icon: Send,
    },
  ];

  const toggle = (key: keyof NotifySelection, available: boolean): void => {
    if (!available) return;
    onChange({ ...value, [key]: !value[key] });
  };

  return (
    <div className="space-y-2">
      <p className="text-[11px] font-medium uppercase tracking-wider text-[#8e918f]">
        Notify me via
      </p>
      <div className="flex flex-wrap gap-2">
        {options.map(({ key, label, available, hint, icon: Icon }) => {
          const checked = available && value[key];
          return (
            <label
              key={key}
              title={hint ?? undefined}
              className={`inline-flex items-center gap-2 rounded-full border px-3.5 py-2 text-xs font-medium transition min-h-[38px] select-none ${
                !available
                  ? "border-[#2b313c] bg-[#161a21] text-[#6d7175] cursor-not-allowed opacity-75"
                  : checked
                    ? "border-[#a8c7fa]/60 bg-[#004a77] text-[#c2e7ff] cursor-pointer"
                    : "border-[#323946] bg-[#1b1f27] text-[#c4c7c5] hover:bg-[#232833] cursor-pointer"
              }`}
            >
              <input
                type="checkbox"
                checked={checked}
                disabled={!available}
                onChange={() => toggle(key, available)}
                className="sr-only"
              />
              <span
                className={`flex h-4 w-4 items-center justify-center rounded-[5px] border text-[10px] ${
                  !available
                    ? "border-[#3b414c]"
                    : checked
                      ? "border-[#a8c7fa] bg-[#a8c7fa] text-[#062e6f]"
                      : "border-[#5f6570]"
                }`}
              >
                {checked ? "✓" : ""}
              </span>
              <Icon className="h-3.5 w-3.5" />
              <span>{label}</span>
              {!available && <span className="text-[10px] text-[#8e918f]">(Locked)</span>}
            </label>
          );
        })}
      </div>

      {(!availability.email || !availability.sms) && (
        <p className="text-[11px] text-[#8e918f]">
          Want{" "}
          {!availability.email && !availability.sms
            ? "Email and SMS"
            : !availability.email
              ? "Email"
              : "SMS"}{" "}
          alerts?{" "}
          <Link to="/settings" className="text-[#a8c7fa] hover:underline">
            Add in Profile & Settings
          </Link>
          .
        </p>
      )}
    </div>
  );
}
