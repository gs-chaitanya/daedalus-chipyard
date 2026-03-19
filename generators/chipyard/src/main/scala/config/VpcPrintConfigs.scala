package chipyard

import org.chipsalliance.cde.config.Config

// Identical to MediumBoomV3Config. No tracing mixins.
// After verilog generation, run inject-vpc-print.py to add s1_vpc $fwrite.
class VpcPrintMediumBoomV3Config extends Config(
  new boom.v3.common.WithNMediumBooms(1) ++
  new chipyard.config.AbstractConfig)
