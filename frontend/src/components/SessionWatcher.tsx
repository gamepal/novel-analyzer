"use client";

import { useEffect, useState } from "react";
import { connect, disconnect, onRevoked } from "@/lib/session";
import { clearSession, getAccessToken } from "@/lib/auth";
import SessionRevokedModal from "./SessionRevokedModal";

export default function SessionWatcher() {
  const [showModal, setShowModal] = useState(false);

  useEffect(() => {
    if (typeof window === "undefined") return;
    if (!getAccessToken()) return;
    connect();
    const off = onRevoked(() => setShowModal(true));
    return () => {
      off();
      disconnect();
    };
  }, []);

  return (
    <SessionRevokedModal
      open={showModal}
      onConfirm={() => {
        clearSession();
        window.location.href = "/login";
      }}
    />
  );
}
