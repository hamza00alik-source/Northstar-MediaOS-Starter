plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
}
val modelCatalogPublicKey = providers.gradleProperty("modelCatalogPublicKey").orElse("").get()
val modelCatalogUrl = providers.gradleProperty("modelCatalogUrl").orElse("").get()
val northstarVersionCode = providers.gradleProperty("northstarVersionCode").orElse("1").get().toInt()
val northstarVersionName = providers.gradleProperty("northstarVersionName").orElse("0.1.0").get()
val releaseKeystorePath = System.getenv("NORTHSTAR_RELEASE_KEYSTORE_PATH")
val releaseStorePassword = System.getenv("NORTHSTAR_RELEASE_STORE_PASSWORD")
val releaseKeyAlias = System.getenv("NORTHSTAR_RELEASE_KEY_ALIAS")
val releaseKeyPassword = System.getenv("NORTHSTAR_RELEASE_KEY_PASSWORD")
val hasReleaseSigning = listOf(releaseKeystorePath, releaseStorePassword, releaseKeyAlias, releaseKeyPassword).all { !it.isNullOrBlank() }

android {
    namespace = "ai.northstar.mediaos"
    compileSdk = 35
    defaultConfig {
        applicationId = "ai.northstar.mediaos"
        minSdk = 26
        targetSdk = 35
        ndk { abiFilters += listOf("arm64-v8a", "armeabi-v7a", "x86_64") }
        versionCode = northstarVersionCode
        versionName = northstarVersionName
        buildConfigField("String", "MODEL_CATALOG_PUBLIC_KEY_X509_BASE64", "\"$modelCatalogPublicKey\"")
        buildConfigField("String", "MODEL_CATALOG_URL", "\"$modelCatalogUrl\"")
    }
    signingConfigs {
        if (hasReleaseSigning) {
            create("northstarRelease") {
                storeFile = file(releaseKeystorePath!!)
                storePassword = releaseStorePassword
                keyAlias = releaseKeyAlias
                keyPassword = releaseKeyPassword
            }
        }
    }
    buildTypes {
        debug {
            applicationIdSuffix = ".debug"
            // When the permanent keystore is configured, sign debug builds with it too
            // so repeated CI debug APKs retain one stable signing identity.
            if (hasReleaseSigning) signingConfig = signingConfigs.getByName("northstarRelease")
        }
        release {
            isMinifyEnabled = false
            if (hasReleaseSigning) signingConfig = signingConfigs.getByName("northstarRelease")
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
    sourceSets["main"].jniLibs.srcDir("src/main/jniLibs")
    externalNativeBuild {
        cmake {
            path = file("src/main/cpp/CMakeLists.txt")
            version = "3.22.1"
        }
    }
    buildFeatures { compose = true; buildConfig = true }
}
dependencies {
    implementation(platform("androidx.compose:compose-bom:2024.12.01"))
    implementation("androidx.activity:activity-compose:1.10.0")
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-tooling-preview")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.8.7")
    implementation("com.microsoft.onnxruntime:onnxruntime-android:1.32.0")
    debugImplementation("androidx.compose.ui:ui-tooling")
}
