plugins {
    id("com.android.application")
}

android {
    namespace = "com.djbellanger.fieldstation"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.djbellanger.fieldstation"
        minSdk = 26
        targetSdk = 35
        versionCode = (System.getenv("GITHUB_RUN_NUMBER") ?: "1").toInt()
        versionName = "1.0." + (System.getenv("GITHUB_RUN_NUMBER") ?: "0")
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
