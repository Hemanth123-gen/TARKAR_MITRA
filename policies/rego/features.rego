# takrar.features: may a feature run? Feature flags can switch features on/off,
# but they are never read by route/transition/access/notify (F-NEVER-OVERRIDES-SAFETY, proved by tests).
package takrar.features

import data.takrar.common

default allow := false

# F-FLAG-ON: a feature runs only if its flag exists and is switched on. Unknown feature = off.
allow if data.features[input.feature].enabled == true

result := {
	"allow": allow,
	"reasons": [r | r := "F-FLAG-ON"; allow],
	"policy_version": common.policy_version,
}
