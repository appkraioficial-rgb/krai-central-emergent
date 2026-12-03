import React from "react";
import { Link } from "react-router-dom";
import { Calendar, ExternalLink, Github, HardDrive, Hash, KeyRound, Mail, MessageCircle } from "lucide-react";
import { PageHeader } from "@/components/Layout";

const LINKS = [
  { name: "GitHub", url: "https://github.com", icon: Github },
  { name: "Gmail", url: "https://mail.google.com", icon: Mail },
  { name: "Calendario", url: "https://calendar.google.com", icon: Calendar },
  { name: "Drive", url: "https://drive.google.com", icon: HardDrive },
  { name: "Slack", url: "https://app.slack.com", icon: Hash },
  { name: "WhatsApp", url: "https://web.whatsapp.com", icon: MessageCircle },
  { name: "Cuentas de correo", url: "https://outlook.live.com", icon: Mail },
];

export default function Connections() {
  return (
    <div>
      <PageHeader eyebrow="Enlaces externos" title="Conexiones" />
      <div className="panel p-5 mb-6 border-[#FFB800]/40 text-sm text-slate-300" data-testid="connections-status-note">
        Por ahora son accesos directos. Que el agente use estas cuentas (leer correo, crear eventos, subir a Drive…) es el siguiente paso: tendrás que iniciar sesión en cada una y aprobar sus permisos.
      </div>
      <div className="grid sm:grid-cols-2 xl:grid-cols-4 gap-4">
        {LINKS.map((l) => (
          <a key={l.name} href={l.url} target="_blank" rel="noreferrer" className="panel panel-hover p-5 flex items-center gap-3" data-testid={`connection-link-${l.name.toLowerCase().replace(/\s/g, "-")}`}>
            <l.icon className="h-5 w-5 text-[#C6F432]" /><span className="flex-1 font-semibold">{l.name}</span><ExternalLink className="h-4 w-4 text-slate-500" />
          </a>
        ))}
        <Link to="/alexa" className="panel panel-hover p-5 flex items-center gap-3 border-[#00E5FF]/40" data-testid="connection-alexa-link">
          <MessageCircle className="h-5 w-5 text-[#00E5FF]" /><span className="flex-1 font-semibold">Alexa (agente por voz)</span>
        </Link>
        <Link to="/credenciales" className="panel panel-hover p-5 flex items-center gap-3" data-testid="connection-credentials-link">
          <KeyRound className="h-5 w-5 text-[#00E5FF]" /><span className="flex-1 font-semibold">Credenciales</span>
        </Link>
      </div>
    </div>
  );
}
