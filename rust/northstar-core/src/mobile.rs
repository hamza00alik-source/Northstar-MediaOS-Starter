//! Mobile-first heterogeneous compute routing.
//! This module selects only verified local backends and never has a remote route.

use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Accelerator { Cpu, Gpu, Npu }

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ThermalStatus { Nominal, Light, Moderate, Severe, Critical }

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct MobileDeviceProfile {
    pub total_ram_mb: u64,
    pub available_ram_mb: u64,
    pub available_storage_mb: u64,
    pub cpu_cores: u16,
    pub supported_accelerators: Vec<Accelerator>,
    pub thermal_status: ThermalStatus,
    pub battery_percent: u8,
    pub charging: bool,
    pub offline_only: bool,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct LocalRuntime {
    pub id: String,
    pub accelerator: Accelerator,
    pub installed: bool,
    /// All required operators for this exact model must be supported.
    pub supports_model_operators: bool,
    pub local_execution: bool,
    pub priority: u16,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct MobileModelRequirements {
    pub model_id: String,
    pub task: String,
    pub package_size_mb: u64,
    pub working_memory_mb: u64,
    pub safety_reserve_mb: u64,
    pub supported_accelerators: Vec<Accelerator>,
    pub cpu_fallback_allowed: bool,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct RuntimeRejection {
    pub runtime_id: String,
    pub reasons: Vec<String>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct RuntimeRoute {
    pub model_id: String,
    pub selected_runtime: Option<String>,
    pub selected_accelerator: Option<Accelerator>,
    pub rejected: Vec<RuntimeRejection>,
}

pub fn route_local_model(
    device: &MobileDeviceProfile,
    requirements: &MobileModelRequirements,
    runtimes: &[LocalRuntime],
) -> RuntimeRoute {
    let mut eligible: Vec<&LocalRuntime> = Vec::new();
    let mut rejected = Vec::new();

    for runtime in runtimes {
        let mut reasons = Vec::new();
        if !runtime.installed { reasons.push("runtime is not installed".into()); }
        if !runtime.local_execution { reasons.push("remote execution is forbidden".into()); }
        if !runtime.supports_model_operators { reasons.push("model operators are unsupported".into()); }
        if !device.supported_accelerators.contains(&runtime.accelerator) {
            reasons.push("accelerator is not available on this device".into());
        }
        if !requirements.supported_accelerators.contains(&runtime.accelerator) {
            reasons.push("model package does not support this accelerator".into());
        }
        if runtime.accelerator == Accelerator::Cpu && !requirements.cpu_fallback_allowed {
            reasons.push("CPU fallback is disabled for this model".into());
        }
        let required_ram = requirements.working_memory_mb.saturating_add(requirements.safety_reserve_mb);
        if device.available_ram_mb < required_ram {
            reasons.push(format!("insufficient free RAM: need {required_ram} MB"));
        }
        if device.available_storage_mb < requirements.package_size_mb {
            reasons.push("insufficient free storage for model package".into());
        }
        if matches!(device.thermal_status, ThermalStatus::Severe | ThermalStatus::Critical) {
            reasons.push("device thermal state blocks new inference jobs".into());
        }
        if reasons.is_empty() { eligible.push(runtime); }
        else { rejected.push(RuntimeRejection { runtime_id: runtime.id.clone(), reasons }); }
    }

    // Prefer NPU, then GPU, then CPU; priority breaks ties within an accelerator.
    eligible.sort_by_key(|runtime| {
        let accelerator_rank = match runtime.accelerator {
            Accelerator::Npu => 0_u8,
            Accelerator::Gpu => 1,
            Accelerator::Cpu => 2,
        };
        (accelerator_rank, runtime.priority, runtime.id.as_str())
    });
    let selected = eligible.first();
    RuntimeRoute {
        model_id: requirements.model_id.clone(),
        selected_runtime: selected.map(|runtime| runtime.id.clone()),
        selected_accelerator: selected.map(|runtime| runtime.accelerator),
        rejected,
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub struct TrainingBudget {
    pub allowed: bool,
    pub max_batch_size: u16,
    pub max_steps_before_yield: u32,
    pub reason: Option<&'static str>,
}

/// Bounded training policy. It pauses rather than overheating or exhausting
/// the device; it never silently offloads training to a server.
pub fn training_budget(device: &MobileDeviceProfile, working_set_mb: u64) -> TrainingBudget {
    if device.available_ram_mb < working_set_mb.saturating_add(512) {
        return TrainingBudget { allowed: false, max_batch_size: 0, max_steps_before_yield: 0,
            reason: Some("insufficient free memory for a safe training batch") };
    }
    if matches!(device.thermal_status, ThermalStatus::Moderate) {
        return TrainingBudget { allowed: true, max_batch_size: 1, max_steps_before_yield: 25,
            reason: Some("thermal-aware micro-batches; yield frequently") };
    }
    if matches!(device.thermal_status, ThermalStatus::Severe | ThermalStatus::Critical) {
        return TrainingBudget { allowed: false, max_batch_size: 0, max_steps_before_yield: 0,
            reason: Some("training paused because the device is too hot") };
    }
    if device.battery_percent < 25 && !device.charging {
        return TrainingBudget { allowed: false, max_batch_size: 0, max_steps_before_yield: 0,
            reason: Some("training paused to protect low battery") };
    }
    TrainingBudget { allowed: true, max_batch_size: 4, max_steps_before_yield: 100,
        reason: if device.charging { None } else { Some("short bounded training window") } }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn device() -> MobileDeviceProfile {
        MobileDeviceProfile {
            total_ram_mb: 8192, available_ram_mb: 4096, available_storage_mb: 20_000,
            cpu_cores: 8, supported_accelerators: vec![Accelerator::Cpu, Accelerator::Gpu, Accelerator::Npu],
            thermal_status: ThermalStatus::Nominal, battery_percent: 80, charging: true, offline_only: true,
        }
    }
    fn requirements() -> MobileModelRequirements {
        MobileModelRequirements {
            model_id: "northstar-image-small".into(), task: "text_to_image".into(),
            package_size_mb: 800, working_memory_mb: 1800, safety_reserve_mb: 512,
            supported_accelerators: vec![Accelerator::Cpu, Accelerator::Gpu, Accelerator::Npu],
            cpu_fallback_allowed: true,
        }
    }

    #[test]
    fn prefers_npu_then_gpu_then_cpu() {
        let runtimes = vec![
            LocalRuntime { id:"cpu".into(), accelerator:Accelerator::Cpu, installed:true, supports_model_operators:true, local_execution:true, priority:1 },
            LocalRuntime { id:"gpu".into(), accelerator:Accelerator::Gpu, installed:true, supports_model_operators:true, local_execution:true, priority:1 },
            LocalRuntime { id:"npu".into(), accelerator:Accelerator::Npu, installed:true, supports_model_operators:true, local_execution:true, priority:1 },
        ];
        let route = route_local_model(&device(), &requirements(), &runtimes);
        assert_eq!(route.selected_runtime.as_deref(), Some("npu"));
    }

    #[test]
    fn rejects_remote_or_uninstalled_runtime() {
        let runtimes = vec![
            LocalRuntime { id:"hosted".into(), accelerator:Accelerator::Gpu, installed:true, supports_model_operators:true, local_execution:false, priority:1 },
            LocalRuntime { id:"missing".into(), accelerator:Accelerator::Cpu, installed:false, supports_model_operators:true, local_execution:true, priority:1 },
        ];
        let route = route_local_model(&device(), &requirements(), &runtimes);
        assert_eq!(route.selected_runtime, None);
        assert_eq!(route.rejected.len(), 2);
    }

    #[test]
    fn low_memory_and_thermal_pressure_block_execution() {
        let mut d = device();
        d.available_ram_mb = 1000;
        d.thermal_status = ThermalStatus::Severe;
        let runtimes = vec![LocalRuntime { id:"cpu".into(), accelerator:Accelerator::Cpu, installed:true, supports_model_operators:true, local_execution:true, priority:1 }];
        let route = route_local_model(&d, &requirements(), &runtimes);
        assert_eq!(route.selected_runtime, None);
    }

    #[test]
    fn training_pauses_when_hot_or_low_battery() {
        let mut d = device();
        d.thermal_status = ThermalStatus::Critical;
        assert!(!training_budget(&d, 1000).allowed);
        d.thermal_status = ThermalStatus::Nominal;
        d.battery_percent = 10;
        d.charging = false;
        assert!(!training_budget(&d, 1000).allowed);
    }
}
