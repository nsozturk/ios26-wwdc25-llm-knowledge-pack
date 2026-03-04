/*
See the LICENSE.txt file for this sample’s licensing information.

Abstract:
A SpriteKit node that represents a character.
*/

import SpriteKit

/// The view model of character sprite image that appears in the `CoffeeShopScene`.
class CharacterSprite: SKSpriteNode {
    
    /// A callback to the view that displays the actual dialog on screen.
    internal var showDialog: ((any Character) -> Void)?
    
    /// A callback to check if the player is close enough to interact with this character.
    internal var checkProximity: ((CGPoint) -> Bool)?
    
    /// A reference to the character.
    private var character: (any Character)?

    required init?(coder aDecoder: NSCoder) {
        super.init(coder: aDecoder)
        character = createCharacter()
        isUserInteractionEnabled = true
        // Ensure there is no anti-aliasing for crisp pixel art.
        texture?.filteringMode = .nearest
    }
    
    init(texture: SKTexture?, size: CGSize) {
        super.init(texture: texture, color: .clear, size: size)
        character = createCharacter()
        isUserInteractionEnabled = true
    }

    /// Create the default character.
    func createCharacter() -> any Character {
        return Barista()
    }

    /// Allow the character sprite image to respond to player interaction.
    #if os(iOS)
    /// The player tapped the character's image.
    override func touchesBegan(_ touches: Set<UITouch>, with event: UIEvent?) {
        startDialog()
    }
    #elseif os(macOS)
    /// The player clicked the character's image.
    override func mouseDown(with event: NSEvent) {
        startDialog()
    }
    #endif

    func startDialog() {
        if let showDialog, let character, let checkProximity {
            if checkProximity(position) {
                showDialog(character)
            }
        }
    }
}

class BaristaSprite: CharacterSprite {
    override func createCharacter() -> any Character {
        Barista()
    }
}

class CustomerLisaSprite: CharacterSprite {
    override func createCharacter() -> any Character {
        CustomerLisa()
    }
}

class GeneratedCustomerSprite: CharacterSprite {
    let character: any Character
    init?(character: any Character) {
        self.character = character
        super.init(
            texture: SKTexture(imageNamed: "Customer2"),
            size: CGSize(width: 76.5, height: 180)
        )
        // Ensure there is no anti-aliasing for crisp pixel art.
        texture?.filteringMode = .nearest
    }
    
    @MainActor required init?(coder aDecoder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }
    
    override func createCharacter() -> any Character {
        character
    }
}
