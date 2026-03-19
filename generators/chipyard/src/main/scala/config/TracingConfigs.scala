package chipyard
import org.chipsalliance.cde.config.{Config}
class TracingMediumBoomV3Config extends Config(new boom.v3.common.WithBoomCommitLogPrintf ++ new chipyard.config.WithTraceIO ++ new boom.v3.common.WithNMediumBooms(1) ++ new chipyard.config.AbstractConfig)
