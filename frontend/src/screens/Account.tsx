import { useState } from "react";
import { Icon } from "../components/Icon";
import { Alert, Button, Card, HouseholdNav, RiderNav, Screen } from "../components/ui";
import { api, ApiError } from "../lib/api";
import { currentFix } from "../lib/geo";
import { useSession } from "../session";

export function Account() {
  const { me, session, signOut, refreshMe } = useSession();
  const [locating, setLocating] = useState(false);
  const [error, setError] = useState<string>();

  // ACC-8: a household can save or replace its home location after registering.
  const saveHome = async () => {
    setLocating(true);
    setError(undefined);
    try {
      const fix = await currentFix();
      await api.saveHomeLocation({ lat: fix.lat, lng: fix.lng });
      await refreshMe();
    } catch (e) {
      setError(e instanceof ApiError || e instanceof Error ? e.message : "Couldn't save your location.");
    } finally {
      setLocating(false);
    }
  };

  return (
    <Screen title="Account" nav={me?.role === "household" ? <HouseholdNav /> : me?.role === "rider" ? <RiderNav /> : undefined}>
      <Card>
        <dl className="facts">
          {me?.name && (
            <div>
              <dt>Name</dt>
              <dd>{me.name}</dd>
            </div>
          )}
          <div>
            <dt>Phone</dt>
            <dd>{session?.user.phone ? `+${session.user.phone.replace(/^\+/, "")}` : "–"}</dd>
          </div>
        </dl>
      </Card>
      {me?.role === "household" && (
        <div className="card">
          <div className="row-between">
            <div>
              <strong>Home location</strong>
              <div className="hint">
                {me.home_location_saved
                  ? "Saved. Pickups at your home go here."
                  : "Not saved yet. Do this while you're at home."}
              </div>
            </div>
            <Button variant="secondary" busy={locating} onClick={saveHome}>
              {me.home_location_saved ? "Update" : "Use GPS"}
            </Button>
          </div>
        </div>
      )}
      {error && <Alert>{error}</Alert>}
      <p className="muted small">
        To change your written address or remove your data, call or visit the Imfucuza supervisor in Madina.
      </p>
      <Button variant="secondary" onClick={signOut}>
        <Icon name="signout" />
        Sign out
      </Button>
    </Screen>
  );
}
