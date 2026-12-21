"use client";

import { useEffect, useState } from "react";

export function Clock() {
  const [date, setDate] = useState("");
  const [time, setTime] = useState("");
  useEffect(() => {
    const upd = () => {
      setDate(new Date().toLocaleDateString("es-CO", { weekday: "short", day: "numeric", month: "short" }));
      setTime(new Date().toLocaleTimeString("es-CO", { hour: "2-digit", minute: "2-digit" }));
    };
    upd();
    const id = setInterval(upd, 1000);
    return () => clearInterval(id);
  }, []);
  if (!date) return <span style={{ minWidth: 140, display: "inline-block" }} />;
  return <span>{date}, {time}</span>;
}
