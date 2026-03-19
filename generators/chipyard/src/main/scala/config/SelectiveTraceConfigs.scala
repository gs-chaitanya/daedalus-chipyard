package chipyard

import org.chipsalliance.cde.config.Config

// MediumBoomV3 without WithTraceIO or WithBoomCommitLogPrintf.
// Use with scripts/selective-trace.py to produce FST traces containing
// only specified module signals (default: BoomFrontend, including s1_vpc).
class SelectiveTraceMediumBoomV3Config extends Config(
  new boom.v3.common.WithNMediumBooms(1) ++
  new chipyard.config.AbstractConfig)
