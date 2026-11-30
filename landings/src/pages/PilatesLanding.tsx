import React, { useEffect } from 'react';

export default function PilatesLanding() {
  useEffect(() => {
    window.location.replace('/pilates/');
  }, []);

  return (
    <div className="min-h-screen flex items-center justify-center bg-background">
      <p className="text-primary-main/70 font-sans text-sm animate-pulse">
        Redirigiendo a Violett Pilates...
      </p>
    </div>
  );
}
