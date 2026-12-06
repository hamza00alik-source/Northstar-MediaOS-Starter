//! JNI entry points for the Android application. Keep this boundary small;
//! domain behavior remains implemented in the Rust core modules.

use jni::objects::JObject;
use jni::sys::jstring;
use jni::JNIEnv;

#[no_mangle]
pub extern "system" fn Java_ai_northstar_mediaos_NativeBridge_coreVersion(
    mut env: JNIEnv<'_>,
    _this: JObject<'_>,
) -> jstring {
    let version = format!("northstar-core/{}", env!("CARGO_PKG_VERSION"));
    env.new_string(version).expect("JNI string allocation failed").into_raw()
}

#[no_mangle]
pub extern "system" fn Java_ai_northstar_mediaos_NativeBridge_mobileRoutingAvailable(
    mut env: JNIEnv<'_>,
    _this: JObject<'_>,
) -> jstring {
    env.new_string("local-cpu-gpu-npu-routing")
        .expect("JNI string allocation failed")
        .into_raw()
}

#[no_mangle]
pub extern "system" fn Java_ai_northstar_mediaos_NativeBridge_trainMotionModel(
    mut env: JNIEnv<'_>,
    _this: JObject<'_>,
) -> jstring {
    let report = crate::minilab::train_motion_bootstrap_json()
        .unwrap_or_else(|error| serde_json::json!({"error": error}).to_string());
    env.new_string(report).expect("JNI string allocation failed").into_raw()
}
