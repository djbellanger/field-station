plugins {
    id("com.android.application")
    id("com.chaquo.python")
}

android {
    namespace = "com.djbellanger.fieldstation"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.djbellanger.fieldstation"
        minSdk = 26
        targetSdk = 35
        // versionName is the real version: bump it when you release (see CHANGELOG.md).
        // versionCode keeps counting up with every CI build so each build installs over the last.
        versionCode = (System.getenv("GITHUB_RUN_NUMBER") ?: "1").toInt()
        versionName = "1.2.0"
        // JASPER runs as Python inside the app (Chaquopy). Phones are arm64; x86_64 is for the emulator.
        ndk { abiFilters += listOf("arm64-v8a", "x86_64") }
    }

    val ks = rootProject.file("signing/fieldstation.jks")
    signingConfigs {
        create("fieldstation") {
            storeFile = ks
            storePassword = "fieldstation"
            keyAlias = "fieldstation"
            keyPassword = "fieldstation"
        }
    }

    buildTypes {
        getByName("debug") {
            if (ks.exists()) signingConfig = signingConfigs.getByName("fieldstation")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

// JASPER: the engine's Python code comes from the JASPER repo, checked out into jasper-src/ by the build
// workflow. The app's own glue is in src/main/python. Without jasper-src the app still builds; JASPER says
// it isn't in this build.
chaquopy {
    defaultConfig {
        version = "3.12"
        pyc { src = false }
    }
    sourceSets {
        getByName("main") {
            srcDir("../jasper-src")
        }
    }
}
